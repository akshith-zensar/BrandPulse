"""Shared brand guidance and passage selection for live drafts and writing trials."""
import re
from datetime import datetime, timezone
from sqlalchemy import select

from db.models import LibraryEntry

# Editable starting points, never represented as signed-off company policy.
PROFILES = {
    "ceat": (
        "drivers", "what changes for their next journey",
        "Use everyday language such as grip, tread and visibility. Open with a familiar driving "
        "situation or a practical question. Aim for 55–90 words. Close with one supported "
        "reminder. Use zero to two relevant hashtags. Avoid scare tactics and safety guarantees.",
    ),
    "kec": (
        "infrastructure project teams", "what this means for planning and delivery",
        "Use precise terms such as site access, milestones and transmission corridors. Start with "
        "a planning constraint and explain its consequence in 90–130 words. Close with a project "
        "decision. Use at most one hashtag. Avoid slogans and claims of project ownership.",
    ),
    "zensar": (
        "enterprise technology leaders", "which technical decision affects a business outcome",
        "Lead with a concrete decision. Explain technical terms only as needed. Connect the news "
        "to an operational decision in 85–125 words. End with a useful evaluation question if "
        "appropriate. Use up to two hashtags. Avoid AI hype and unverified returns.",
    ),
    "raychem": (
        "electrical engineers and maintenance teams", "how operating conditions affect equipment reliability",
        "Start with the specific equipment or project in the news. Use engineering terms from the "
        "source. Aim for 65–105 words when enough evidence is available. Ask one relevant question "
        "for the maintenance team. Avoid hashtags, invented specifications and unsupported promises.",
    ),
}

# Specific terms in body text can establish relevance even in a long article.
SIGNALS = {
    "ceat": r"tyres?|tires?|motorists?|driving|drivers?|road safety|wet grip|tread",
    "kec": r"infrastructure|construction|transmission (?:lines?|towers?|projects?)|power grid|power projects?|railways?",
    "zensar": r"ai|artificial intelligence|software|cloud computing|cybersecurity|data analytics|automation|machine learning|digital transformation",
    "raychem": r"electrical|cables?|substations?|grid|transmission lines?|industrial heating|power distribution|transformers?",
}


def guide_for(key):
    reader, focus, wording = PROFILES[key]
    return f"Write for {reader}. Explain {focus}. {wording}"


def signal(key, text):
    return re.search(rf"\b(?:{SIGNALS[key]})\b", text, re.I)


def passages(text, business):
    """Keep the original order, including adjacent qualifications around key passages."""
    if len(text) <= 12000:
        return text
    units = []
    for part in re.split(r"\n+|(?<=[.!?])\s+", text):
        part = part.strip()
        units.extend(part[i:i+650] for i in range(0, len(part), 650))
    priority = []
    for i, part in enumerate(units):
        correction = bool(re.search(r"\b(correction|update|clarification|retract\w*|however|revised|no longer)\b", part, re.I))
        relevance = sum(t.casefold() in part.casefold() for t in business.topics)
        score = 100 * correction + 20 * bool(signal(business.business_id, part)) + relevance
        priority.append((score, i))
    chosen = {0, len(units)-1}
    remaining = 12000 - sum(len(units[i])+1 for i in chosen)
    for _, i in sorted(priority, reverse=True):
        group = set(range(max(i-1, 0), min(i+2, len(units)))) - chosen
        cost = sum(len(units[j])+1 for j in group)
        if cost <= remaining:
            chosen.update(group)
            remaining -= cost
    return "\n".join(units[i] for i in sorted(chosen))


def today():
    return datetime.now(timezone.utc).date().isoformat()


def entry_data(row):
    return {key: getattr(row, key) for key in (
        "entry_id", "version", "kind", "content", "reviewer", "source", "expires", "note", "status"
    )}


async def library(session, key):
    rows = (await session.scalars(select(LibraryEntry).where(
        LibraryEntry.business_id == key
    ).order_by(LibraryEntry.version.desc()))).all()
    latest = {}
    for row in rows:
        latest.setdefault(row.entry_id, row)
    return list(latest.values())


def active(row):
    return row.status == "approved" and (not row.expires or row.expires >= today())


def terms(text):
    words = set(re.findall(r"\b[\w]+(?:[-/]\w+)+\b|\b\w{3,}\b|\bai\b", text.casefold()))
    return words.difference(
        "the and for with this that from are was will have has our your their into how what about "
        "more than can may would could its when had been one they but why you new over also these "
        "which were should all there through after today".split()
    )


def context_for(business, rows, title, text):
    reader, angle, _ = PROFILES[business.business_id]
    valid = [row for row in rows if active(row)]
    guide = next((row for row in valid if row.kind == "guide"), None)
    query = terms(title + " " + text)
    facts = []
    for row in valid:
        if row.kind == "fact":
            words = terms(row.content)
            matches = query & words
            if len(matches) >= 2 or any(any(c.isdigit() for c in w) for w in matches):
                facts.append((len(matches), entry_data(row)))
    facts.sort(key=lambda pair: -pair[0])
    return {
        "reader": reader, "angle": angle,
        "guide": guide.content if guide else guide_for(business.business_id),
        "guide_version": guide.version if guide else None,
        "facts": [fact for _, fact in facts[:3]],
        "passages": passages(text, business),
    }
