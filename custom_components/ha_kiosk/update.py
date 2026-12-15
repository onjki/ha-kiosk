"""The signed package travels with the installed HA integration."""
import asyncio
import base64
import json
from pathlib import Path

from homeassistant.components.update import UpdateEntity, UpdateEntityFeature
from homeassistant.exceptions import HomeAssistantError

from .entity import KioskEntity


def load_release():
    package = json.loads(Path(__file__).with_name("tablet.json").read_bytes())
    return json.loads(base64.b64decode(package["data"]))["version"], package


class TabletUpdate(KioskEntity, UpdateEntity):
    _attr_supported_features = UpdateEntityFeature.INSTALL
    _attr_title = "HA Kiosk tablet software"
    _attr_release_summary = "Updates the agent and display service. Preserves settings and pairing."

    def __init__(self, tablet, release):
        super().__init__(tablet, "tablet_update", "Tablet software")
        self._attr_latest_version, self.package = release

    @property
    def installed_version(self):
        return self.coordinator.data.get("version")

    @property
    def available(self):
        return super().available and self.coordinator.data.get("update_status", "unavailable") != "unavailable"

    async def async_install(self, version=None, backup=False, **kwargs):
        if version not in (None, self.latest_version) or not self.available:
            raise HomeAssistantError("Check the tablet bootstrap and requested version")
        await self.coordinator.command("upgrade", self.package)
        # The agent restarts during installation. Wait for the broker's final result.
        for _ in range(120):
            await asyncio.sleep(2)
            if not self.coordinator.last_update_success:
                continue
            status = self.coordinator.data.get("update_status")
            if status in ("rolled_back", "failed"):
                raise HomeAssistantError(f"Tablet update {status}. Check kiosk-updater.log")
            if status == "installed" and self.installed_version == self.latest_version:
                return
        raise HomeAssistantError("Tablet did not confirm a saved update. Check the reported version.")


async def async_setup_entry(hass, entry, async_add_entities):
    release = await hass.async_add_executor_job(load_release)
    async_add_entities([TabletUpdate(entry.runtime_data, release)])
