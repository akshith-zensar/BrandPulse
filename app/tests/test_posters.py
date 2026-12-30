import base64
import io
import json
from types import SimpleNamespace
from uuid import UUID

import httpx
import pytest
from PIL import Image

from services import posters


@pytest.mark.parametrize("business", ["ceat", "kec", "zensar", "raychem"])
def test_template(business):
    png = posters.render(business, "W" * 90, None)
    assert Image.open(io.BytesIO(png)).size == (1080, 1080)


@pytest.mark.asyncio
@pytest.mark.parametrize("censored", [True, False])
async def test_horde_uses_only_generic_scene(monkeypatch, censored):
    photo = io.BytesIO()
    Image.new("RGB", (1024, 576), "blue").save(photo, "WEBP")
    settings = SimpleNamespace(groq_api_key="test", ai_horde_api_key="")
    monkeypatch.setattr(posters, "get_settings", lambda: settings)

    class Picker:
        async def ainvoke(self, messages):
            return SimpleNamespace(content="2")

    monkeypatch.setattr(posters, "get_llm", lambda **kw: Picker())

    def respond(request):
        if request.method == "POST":
            data = json.loads(request.content)
            assert data["models"] == ["SDXL 1.0"]
            assert "railway bridge" in data["prompt"]
            assert "private" not in request.content.decode()
            return httpx.Response(202, json={"id": "8915986e-e809-41a8-8204-192c950af121"})
        if "/check/" in request.url.path:
            return httpx.Response(200, json={"done": True})
        return httpx.Response(200, json={"generations": [{
            "censored": censored, "img": base64.b64encode(photo.getvalue()).decode(),
        }]})

    client = httpx.AsyncClient
    monkeypatch.setattr(posters.httpx, "AsyncClient", lambda **kw: client(transport=httpx.MockTransport(respond)))
    pending = await posters.create_poster("kec", "private draft", "private title", True)
    task = posters.create_poster("kec", "private draft", "private title", True, UUID(pending["job_id"]))
    if censored:
        with pytest.raises(posters.PosterError):
            await task
    else:
        image = Image.open(io.BytesIO(await task))
        assert image.getpixel((500, 200))[2] > 240


@pytest.mark.asyncio
async def test_waiting_for_worker_does_not_resubmit(monkeypatch):
    job = UUID("8915986e-e809-41a8-8204-192c950af121")

    def respond(request):
        assert request.method == "GET"
        assert request.url.path.endswith(f"/check/{job}")
        return httpx.Response(200, json={"done": False, "queue_position": 991, "wait_time": 1886})

    client = httpx.AsyncClient(transport=httpx.MockTransport(respond))
    monkeypatch.setattr(posters.httpx, "AsyncClient", lambda **kw: client)
    result = await posters.create_poster("ceat", "private text", "Rain", True, job)
    assert result == {"job_id": str(job), "position": 991, "wait_seconds": 1886}
