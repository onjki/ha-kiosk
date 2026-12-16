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
        for key in ("sleep_delay", "off_delay", "night_level", "brightness_limit", "charge_limit"):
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


async def async_setup_entry(hass, entry):
    tablet = Tablet(hass, entry)
    try:
        reader = await tablet.open()
    except PairingError as exc:
        raise ConfigEntryAuthFailed("Check the tablet pairing key") from exc
    except (OSError, TimeoutError, ValueError) as exc:
        raise ConfigEntryNotReady("Cannot contact kiosk") from exc
    entry.runtime_data = tablet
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
