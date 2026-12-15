from homeassistant.components.button import ButtonEntity
from .entity import KioskEntity


class Action(KioskEntity, ButtonEntity):
    async def async_press(self):
        await self.coordinator.command(self.key)


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(Action(entry.runtime_data, op, name) for op, name in
                       [("wake", "Wake"), ("sleep", "Night clock"), ("reload", "Reload dashboard")])
