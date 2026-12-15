"""A single-use callback for the config flow. Camera frames stay on the phone."""
import asyncio
from pathlib import Path
import re
import secrets
from aiohttp import web
from homeassistant.components.http import HomeAssistantView
from homeassistant.helpers.network import get_url

PATH = "/api/ha_kiosk/enroll"
REGISTRY = "ha_kiosk_scan_callbacks"


def scanner_url(hass, flow_id):
    base = get_url(hass, require_ssl=True, prefer_external=True)
    if REGISTRY not in hass.data:
        hass.data[REGISTRY] = {}
        hass.http.register_view(Scan(hass))
    callbacks = hass.data[REGISTRY]
    key = secrets.token_urlsafe(32)
    callbacks[key] = flow_id
    asyncio.get_running_loop().call_later(300, callbacks.pop, key, None)
    return base + PATH + "#" + key


class Scan(HomeAssistantView):
    url = PATH
    name = "api:ha_kiosk:enroll"
    requires_auth = False

    def __init__(self, hass):
        self.hass = hass

    async def get(self, request):
        def page():
            path = Path(__file__).parent
            return (path / "scan.html").read_text("utf-8").replace(
                "/* decoder */", (path / "jsQR.js").read_text("utf-8"))
        html = await self.hass.async_add_executor_job(page)
        return web.Response(text=html, content_type="text/html", headers={
            "Cache-Control": "no-store", "Referrer-Policy": "no-referrer",
            "Content-Security-Policy": "default-src 'none'; script-src 'unsafe-inline'; "
            "style-src 'unsafe-inline'; media-src 'self' blob:; connect-src 'self'; frame-ancestors 'none'"})

    async def post(self, request):
        if request.content_type != "application/json" or not 0 < (request.content_length or 0) < 256:
            raise web.HTTPBadRequest()
        try:
            data = await request.json()
        except ValueError as exc:
            raise web.HTTPBadRequest() from exc
        if not isinstance(data, dict) or not isinstance(data.get("key"), str):
            raise web.HTTPBadRequest()
        code = data.get("code")
        if not isinstance(code, str) or not re.fullmatch(r"[a-f0-9]{32}|[0-9]{8}", code):
            raise web.HTTPBadRequest()
        flow = self.hass.data[REGISTRY].pop(data["key"], None)
        if not flow:
            raise web.HTTPForbidden()
        await self.hass.config_entries.flow.async_configure(flow_id=flow, user_input={"scan": code})
        return web.Response(text="OK")
