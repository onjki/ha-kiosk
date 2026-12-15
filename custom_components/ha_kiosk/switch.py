from homeassistant.components.switch import SwitchEntity
from .entity import KioskEntity


class Automatic(KioskEntity, SwitchEntity):
    @property
    def is_on(self):
        return self.coordinator.data.get("auto")

    async def async_turn_on(self, **kwargs):
        await self.coordinator.command("auto", True)

    async def async_turn_off(self, **kwargs):
        await self.coordinator.command("auto", False)


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([Automatic(entry.runtime_data, "auto", "Automatic brightness")])
