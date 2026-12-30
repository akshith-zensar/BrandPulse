"""Poster backgrounds use a closed scene list. Only Pillow receives branding."""
import asyncio
import base64
import io
import ssl
from pathlib import Path
from uuid import UUID

import httpx
import truststore
from PIL import Image, ImageDraw, ImageFont, ImageOps

from shared.config import get_settings
from shared.llm import get_llm

HORDE = "https://aihorde.net/api/v2/generate"
# Starter palettes, pending confirmation by each marketing team.
BRANDS = {
    "ceat": ("CEAT", "#092255", "#FF8B40", (
        "car tyre on a wet open road, reflections in rain",
        "winding mountain highway at dawn, single car in the distance",
        "close up of rubber tyre tread on asphalt in sunlight")),
    "kec": ("KEC International", "#082C48", "#70D5FA", (
        "electricity transmission towers stretching across green hills at dawn",
        "steel railway bridge over a wide river in morning mist",
        "construction cranes above a modern skyline at sunset")),
    "zensar": ("Zensar", "#261446", "#C5A4FF", (
        "abstract neural network, luminous violet points, deep blue background",
        "symmetric data centre aisle with soft lavender lighting",
        "flowing ribbons of blue optical fibres in a dark studio")),
    "raychem": ("Raychem RPG", "#391629", "#FF8176", (
        "industrial electrical substation at golden hour",
        "macro photograph of insulated industrial power cables with copper cores",
        "high voltage ceramic insulators against a clear sky")),
}


class PosterError(RuntimeError):
    pass


async def choose_scene(business: str, text: str) -> str:
    scenes = BRANDS[business][3]
    if get_settings().groq_api_key:
        llm = get_llm(max_tokens=8, streaming=False)
        try:
            result = await asyncio.wait_for(llm.ainvoke([
                ("system", f"Pick the most relevant photo for this post. Return 1, 2 or 3 only. Options: {list(scenes)}"),
                ("human", text[:2000]),
            ]), timeout=8)
            choice = str(result.content).strip()
            if choice in {"1", "2", "3"}:
                return scenes[int(choice) - 1]
        except Exception:
            # The scene picker is optional. Never forward free-form output.
            pass
        finally:
            if getattr(llm, "http_async_client", None):
                await llm.http_async_client.aclose()
    return scenes[0]


async def horde_background(scene: str, job: UUID | None) -> bytes | dict:
    payload = {
        "prompt": f"{scene}, editorial photography, panoramic composition, sharp focus ### text, logos, lettering, watermark, people",
        "models": ["SDXL 1.0"],
        "params": {"width": 1024, "height": 576, "steps": 20, "n": 1},
        "r2": False, "shared": False, "nsfw": False, "censor_nsfw": True,
    }
    headers = {"apikey": get_settings().ai_horde_api_key or "0000000000",
               "Client-Agent": "BrandPulse:1.0:pilot"}
    async with httpx.AsyncClient(headers=headers, timeout=15,
                                 verify=truststore.SSLContext(ssl.PROTOCOL_TLS_CLIENT)) as client:
        if job is None:
            response = await client.post(f"{HORDE}/async", json=payload)
            if response.status_code in (401, 403):
                raise PosterError("AI Horde declined this request. Check the API key or use the local template.")
            if response.status_code in (429, 503):
                raise PosterError("AI Horde is busy. Try later or use the local template.")
            return {"job_id": str(UUID(response.raise_for_status().json()["id"]))}

        check = await client.get(f"{HORDE}/check/{job}")
        if check.status_code == 404:
            raise PosterError("This image request expired. Generate a new poster.")
        status = check.raise_for_status().json()
        if status.get("faulted"):
            raise PosterError("SDXL generation failed. Try again or use the local template.")
        if not status.get("done"):
            return {"job_id": str(job), "position": status.get("queue_position"),
                    "wait_seconds": status.get("wait_time")}
        response = await client.get(f"{HORDE}/status/{job}")
        generations = response.raise_for_status().json()["generations"]
        if not generations or generations[0].get("censored"):
            raise PosterError("No usable background was returned. Try the local template.")
        data = generations[0]["img"]
        if not isinstance(data, str) or len(data) > 12_000_000:
            raise PosterError("Invalid image from AI Horde.")
        return base64.b64decode(data, validate=True)


def _font(size):
    for name in ("DejaVuSans-Bold.ttf", "arialbd.ttf", "Arial Bold.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default(size=size)


def _layout(headline):
    for size in range(84, 27, -2):
        font = _font(size)
        lines = [""]
        for word in headline.split():
            trial = (lines[-1] + " " + word).strip()
            if font.getlength(trial) <= 928:
                lines[-1] = trial
            else:
                if lines[-1]:
                    lines.append("")
                for char in word:
                    if font.getlength(lines[-1] + char) > 928:
                        lines.append("")
                    lines[-1] += char
        if len(lines) * size * 1.2 <= 330:
            return font, lines
    raise PosterError("Shorten the headline to fit the poster.")


def render(business: str, headline: str, background: bytes | None) -> bytes:
    name, ink, accent, _ = BRANDS[business]
    canvas = Image.new("RGB", (1080, 1080), ink)
    if background is not None:
        with Image.open(io.BytesIO(background), formats=["WEBP", "PNG", "JPEG"]) as photo:
            if photo.width * photo.height > 4_000_000:
                raise PosterError("Background is too large.")
            canvas.paste(ImageOps.fit(photo.convert("RGB"), (1080, 600)))
    else:
        art = Image.new("RGB", (1080, 600), accent)
        pen = ImageDraw.Draw(art)
        for i in range(36):
            r = 60 + i * 30
            x, y = 835 - i * 9, 170 + i * 6
            pen.ellipse((x-r, y-r, x+r, y+r), outline=ink, width=4+i//3)
        canvas.paste(art)
    draw = ImageDraw.Draw(canvas)
    draw.rectangle((0, 600, 1080, 609), fill=accent)
    logo_path = Path(__file__).resolve().parents[1] / "assets" / "logos" / f"{business}.png"
    if logo_path.is_file():
        with Image.open(logo_path) as logo:
            logo = logo.convert("RGBA")
            logo.thumbnail((260, 62))
            draw.rounded_rectangle((76, 627, 108 + logo.width, 705), 10, fill="white")
            canvas.paste(logo, (92, 666 - logo.height // 2), logo)
    else:
        draw.text((76, 644), name, font=_font(36), fill=accent)
    font, lines = _layout(headline)
    for i, line in enumerate(lines):
        draw.text((76, 726 + int(i * font.size * 1.2)), line, font=font, fill="white", anchor="lt")
    output = io.BytesIO()
    canvas.save(output, "PNG")
    return output.getvalue()


async def create_poster(
    business: str, text: str, headline: str, use_ai: bool, job: UUID | None = None,
) -> bytes | dict:
    if business not in BRANDS:
        raise PosterError("This business needs a poster template.")
    try:
        photo = None
        if use_ai:
            scene = await choose_scene(business, text) if job is None else ""
            photo = await horde_background(scene, job)
            if isinstance(photo, dict):
                return photo
        return await asyncio.to_thread(render, business, headline, photo)
    except TimeoutError as exc:
        raise PosterError("The SDXL queue took too long. Try again later or use the local template.") from exc
    except (httpx.HTTPError, OSError, ValueError, KeyError, TypeError, Image.DecompressionBombError) as exc:
        raise PosterError("Could not prepare the poster. Try again or use the local template.") from exc
