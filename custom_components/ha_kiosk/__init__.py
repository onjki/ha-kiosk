"""Direct LAN integration for Alpine HA Kiosk tablets."""
import asyncio
import json

from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady, HomeAssistantError
from homeassistant.helpers import device_registry as dr
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator
import logging

from .client import connect, receive, PairingError

DOMAIN = "ha_kiosk"
PLATFORMS = ["sensor", "light", "button", "switch", "number", "update", "media_player"]


async def async_setup(hass, config):
    import voluptuous as vol
    from homeassistant.helpers.service import async_register_platform_entity_service

    async_register_platform_entity_service(
        hass, DOMAIN, "show_overlay", entity_domain="light", func="async_show_overlay",
        schema={
            vol.Required("message"): vol.All(str, vol.Length(min=1, max=320)),
            vol.Optional("duration", default=10): vol.All(vol.Coerce(int), vol.Range(min=3, max=120)),
            vol.Optional("camera"): vol.Match(r"^camera\.[a-z0-9_]+$"),
        },
    )
    return True


class Tablet(DataUpdateCoordinator):
    def __init__(self, hass, entry):
        super().__init__(hass, logging.getLogger(__name__), name=DOMAIN, config_entry=entry)
        self.entry = entry
        self.writer = None
        self.pending = {}
        self.seq = 0

    def publish_state(self, data):
        """Keep the registry in sync across agent restarts and rollbacks."""
        version = data.get("version")
        if version and version != (self.data or {}).get("version"):
            registry = dr.async_get(self.hass)
            device = registry.async_get_device(identifiers={(DOMAIN, self.entry.unique_id)})
            # On first pairing the entities create the device from the initial state.
            if device and device.sw_version != version:
                registry.async_update_device(device.id, sw_version=version)
        self.async_set_updated_data(data)

    async def open(self):
        reader, self.writer, data = await connect(self.entry.data["host"], self.entry.data["pairing"])
        for key in ("sleep_delay", "off_delay", "night_level", "brightness_limit", "charge_limit",
                    "wave_enabled", "wave_drop"):
            if key in data and key in self.entry.options and self.entry.options[key] != data[key]:
                self.writer.write(json.dumps({"op": key, "value": self.entry.options[key]}).encode() + b"\n")
        if "dashboard" in self.entry.options and data.get("dashboard_config") in ("managed", "local"):
            self.writer.write(json.dumps({"op": "dashboard", "value": self.entry.options["dashboard"]}).encode() + b"\n")
        self.publish_state(data)
        return reader

    async def run(self, reader):
        delay = 2
        try:
            while True:
                try:
                    if reader is None:
                        reader = await self.open()
                    msg = await receive(reader)
                    delay = 2
                    self.publish_state(msg["state"])
                    future = self.pending.get(msg.get("id"))
                    if future and not future.done():
                        future.set_result(msg.get("error"))
                except (OSError, ValueError, TimeoutError, PairingError) as exc:
                    self.close()
                    reader = None
                    self.async_set_update_error(exc)
                    await asyncio.sleep(delay)
                    delay = min(60, delay * 2)
        finally:
            self.close()

    def close(self):
        if self.writer:
            self.writer.close()
            self.writer = None
        for future in self.pending.values():
            if not future.done():
                future.set_result("disconnected")

    async def overlay(self, message, duration, camera):
        from homeassistant.helpers import entity_registry as er
        from .live import start_preview

        entity = er.async_get(self.hass).async_get(camera) if camera else None
        live = bool(entity and entity.platform == "eufy_security"
                    and self.data.get("live_preview")
                    and self.hass.services.has_service("eufy_security", "start_p2p_livestream"))
        await self.command("overlay", dict(message=message, duration=duration,
                                           camera=camera, live=live))
        if live:
            start_preview(self.hass, camera, duration)

    async def command(self, op, value=None):
        if self.writer is None:
            raise HomeAssistantError("Tablet unavailable")
        self.seq += 1
        key = self.seq
        future = self.pending[key] = asyncio.get_running_loop().create_future()
        try:
            self.writer.write(json.dumps(dict(id=key, op=op, value=value)).encode() + b"\n")
            err = await asyncio.wait_for(future, 22 if op == "upgrade" else 6)
            if err:
                raise HomeAssistantError(f"Kiosk command failed ({err})")
        except (OSError, TimeoutError) as exc:
            raise HomeAssistantError("No response from tablet") from exc
        finally:
            self.pending.pop(key, None)


def watch_doorbell(hass, entry):
    from homeassistant.helpers.event import async_track_state_change_event

    config = entry.options.get("doorbell", {})
    if not config:
        return

    async def ring(event):
        old = event.data.get("old_state")
        new = event.data.get("new_state")
        if not old or not new or old.state != "off" or new.state != "on":
            return
        tablet = entry.runtime_data
        if tablet.last_update_success and tablet.data.get("overlay_supported"):
            try:
                await tablet.overlay(new.name, 60, config["door_camera"])
            except HomeAssistantError as exc:
                logging.getLogger(__name__).warning("Doorbell display failed: %s", exc)

    return async_track_state_change_event(hass, [config["ring_sensor"]], ring)


async def async_setup_entry(hass, entry):
    tablet = Tablet(hass, entry)
    try:
        reader = await tablet.open()
    except PairingError as exc:
        raise ConfigEntryAuthFailed("Check the tablet pairing key") from exc
    except (OSError, TimeoutError, ValueError) as exc:
        raise ConfigEntryNotReady("Cannot contact kiosk") from exc
    entry.runtime_data = tablet
    unsubscribe = watch_doorbell(hass, entry)
    doorbell = entry.options.get("doorbell")

    async def options_changed(hass, updated):
        nonlocal unsubscribe, doorbell
        if updated.options.get("doorbell") != doorbell:
            if unsubscribe:
                unsubscribe()
            doorbell = updated.options.get("doorbell")
            unsubscribe = watch_doorbell(hass, updated)

    entry.async_on_unload(entry.add_update_listener(options_changed))
    entry.async_on_unload(lambda: unsubscribe() if unsubscribe else None)
    tablet.task = entry.async_create_background_task(hass, tablet.run(reader), "ha_kiosk_stream")
    entry.async_on_unload(tablet.task.cancel)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass, entry):
    if await hass.config_entries.async_unload_platforms(entry, PLATFORMS):
        entry.runtime_data.task.cancel()
        entry.runtime_data.close()
        return True
    return False
