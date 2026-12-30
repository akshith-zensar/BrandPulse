"""Brand library and business match feedback."""
from datetime import date
from typing import Annotated, Literal
from uuid import uuid4

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, ConfigDict, Field
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from db import base
from db.models import BusinessUnit, Draft, LibraryEntry, MatchFeedback, Story, WritingCase
from services.writing import PROFILES, active, entry_data, guide_for, library, today

router = APIRouter(prefix="/writing")
Name = Annotated[str, Field(min_length=1, max_length=120)]


class Form(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True, extra="forbid")


class Resource(Form):
    kind: Literal["guide", "example", "fact"]
    content: str = Field(min_length=1, max_length=4000)
    source: str = Field(min_length=1, max_length=500)
    reviewer: Name
    note: str = Field(default="", max_length=500)
    expires: date | None = None
    entry_id: str | None = None
    version: int = 0
    draft_id: str | None = None
    confirmed: Literal[True]


class Flag(Form):
    issue: Literal["Wrong match", "Missed business", "Clear"]
    note: str = Field(default="", max_length=500)


async def business(session, key):
    unit = await session.get(BusinessUnit, key)
    if key not in PROFILES or not unit or not unit.enabled:
        raise HTTPException(404, "Unknown business.")
    return unit


async def save(session):
    try:
        await session.commit()
    except IntegrityError as exc:
        raise HTTPException(409, "Another reviewer saved first. Refresh the page.") from exc


@router.get("/{key}")
async def workspace(key: str):
    async with base.AsyncSessionLocal() as session:
        unit = await business(session, key)
        entries = await library(session, key)
        return {
            "name": unit.name,
            "starter": guide_for(key),
            "entries": [{**entry_data(row), "active": active(row)} for row in entries],
        }


@router.post("/{key}/library")
async def put_entry(key: str, data: Resource):
    async with base.AsyncSessionLocal() as session:
        await business(session, key)
        entries = await library(session, key)
        uid = f"guide-{key}" if data.kind == "guide" else data.entry_id
        previous = next((r for r in entries if r.entry_id == uid), None)
        if previous and (previous.kind != data.kind or previous.version != data.version):
            raise HTTPException(409, "This entry has changed. Refresh and try again.")
        if not previous and (data.entry_id or data.version):
            raise HTTPException(404, "Entry not found in this business.")
        if data.kind == "fact" and (not data.expires or data.expires.isoformat() <= today()):
            raise HTTPException(422, "Give the verified fact a future expiry date.")
        if data.kind != "fact" and data.expires:
            raise HTTPException(422, "Only facts have an expiry date.")
        if data.draft_id:
            draft = await session.get(Draft, data.draft_id)
            if (data.kind != "example" or not draft or draft.business_id != key
                    or draft.status != "approved" or data.content != (draft.edited_text or draft.initial_text).strip()):
                raise HTTPException(409, "Select an approved draft for this business.")
        if data.kind == "example":
            if any(r.kind == "example" and active(r) and r.entry_id != uid
                   and r.content.casefold() == data.content.casefold() for r in entries):
                raise HTTPException(409, "This example is already in the library.")
            # Keep archived practice copy out of the live library.
            trials = await session.scalars(select(WritingCase))
            for case in trials:
                for version in (case.original, case.comparison):
                    if version and version["draft"].strip().casefold() == data.content.casefold():
                        raise HTTPException(409, "Keep practice drafts out of the example library.")
        row = LibraryEntry(
            entry_id=uid or str(uuid4()), version=data.version + 1, business_id=key,
            status="approved", kind=data.kind, content=data.content, reviewer=data.reviewer,
            source=f"Approved draft {data.draft_id}" if data.draft_id else data.source,
            expires=data.expires.isoformat() if data.expires else None, note=data.note,
        )
        session.add(row)
        await save(session)
        return entry_data(row)


@router.delete("/{key}/library/{uid}/{version}")
async def retire(key: str, uid: str, version: int):
    async with base.AsyncSessionLocal() as session:
        await business(session, key)
        row = next((r for r in await library(session, key) if r.entry_id == uid), None)
        if not row or row.version != version:
            raise HTTPException(409, "Entry unavailable or changed.")
        row.status = "retired"
        await save(session)
        return {"retired": True}


@router.put("/{key}/stories/{story_id}")
async def flag_match(key: str, story_id: str, data: Flag):
    async with base.AsyncSessionLocal() as session:
        await business(session, key)
        story = await session.get(Story, story_id)
        if not story or story.status == "stopped":
            raise HTTPException(404, "Story unavailable for feedback.")
        matched = await session.scalar(select(Draft.draft_id).where(
            Draft.story_id == story_id, Draft.business_id == key))
        expected = "Wrong match" if matched else "Missed business"
        if data.issue not in (expected, "Clear"):
            raise HTTPException(409, "Check the current story matches.")
        row = await session.get(MatchFeedback, (story_id, key))
        if data.issue == "Clear":
            if row:
                await session.delete(row)
        else:
            await session.merge(MatchFeedback(story_id=story_id, business_id=key,
                                              issue=data.issue, note=data.note))
        await save(session)
        return {"issue": data.issue}
