"""Share a bounded Eufy P2P session between overlapping kiosk previews."""
import asyncio
import logging

_LOG = logging.getLogger(__name__)


def start_preview(hass, camera, duration):
    sessions = hass.data.setdefault("ha_kiosk_preview_sessions", {})
    loop = asyncio.get_running_loop()
    deadline = loop.time() + duration
    if camera in sessions:
        sessions[camera] = max(deadline, sessions[camera])
        return
    sessions[camera] = deadline
    hass.async_create_background_task(
        _preview(hass, camera, sessions), f"HA Kiosk live {camera}"
    )


async def _preview(hass, camera, sessions):
    loop = asyncio.get_running_loop()
    owned = False

    async def call(action):
        await hass.services.async_call(
            "eufy_security", f"{action}_p2p_livestream",
            {"entity_id": camera}, blocking=True,
        )

    try:
        if not hass.states.is_state(camera, "idle"):
            return  # Leave other viewers' streams alone.
        for attempt in range(2):
            try:
                async with asyncio.timeout(25):
                    await call("start")
                owned = True
                break
            except Exception as exc:
                if hass.states.is_state(camera, "streaming"):
                    owned = True
                    break
                if attempt or sessions[camera] - loop.time() < 8:
                    _LOG.warning("Eufy preview failed for %s (%s)", camera, type(exc).__name__)
                    return
                await asyncio.sleep(2)
        while (remaining := sessions[camera] - loop.time()) > 0:
            await asyncio.sleep(remaining)
    finally:
        sessions.pop(camera, None)
        if owned:
            try:
                async with asyncio.timeout(15):
                    await call("stop")
            except Exception as exc:
                _LOG.warning("Check Eufy stream stop for %s (%s)", camera, type(exc).__name__)
