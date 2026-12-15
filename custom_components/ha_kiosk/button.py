from homeassistant.components.button import ButtonEntity
from .entity import KioskEntity


class Action(KioskEntity, ButtonEntity):
    def __init__(self, tablet, key, name):
        super().__init__(tablet, key, name)
        self._attr_entity_registry_enabled_default = key != "reboot"

    @property
    def available(self):
        if self.key in ("restart_browser", "reboot"):
            return super().available and self.coordinator.data.get("update_status", "unavailable") != "unavailable"
        return super().available

    async def async_press(self):
        await self.coordinator.command(self.key)


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(Action(entry.runtime_data, op, name) for op, name in
                       [("wake", "Wake"), ("sleep", "Night clock"), ("reload", "Reload dashboard"),
                        ("restart_browser", "Restart browser"), ("reboot", "Reboot tablet")])
