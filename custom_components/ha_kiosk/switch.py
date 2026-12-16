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


class WaveWake(KioskEntity, SwitchEntity):
    @property
    def available(self):
        return super().available and self.key in self.coordinator.data

    @property
    def is_on(self):
        return self.coordinator.data.get(self.key)

    async def _set(self, enabled):
        await self.coordinator.command(self.key, enabled)
        entry = self.coordinator.entry
        self.hass.config_entries.async_update_entry(entry, options={**entry.options, self.key: enabled})

    async def async_turn_on(self, **kwargs):
        await self._set(True)

    async def async_turn_off(self, **kwargs):
        await self._set(False)


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([Automatic(entry.runtime_data, "auto", "Automatic brightness"),
                        WaveWake(entry.runtime_data, "wave_enabled", "Wave to wake")])
