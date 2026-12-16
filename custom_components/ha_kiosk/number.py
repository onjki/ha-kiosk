"""Screen policy settings restored by HA when the tablet reconnects."""
from homeassistant.components.number import NumberEntity, NumberMode
from homeassistant.const import EntityCategory
from .entity import KioskEntity

SETTINGS = {
    "wave_drop": ("Wave light reduction", 30, 95, "%"),
    "charge_limit": ("Battery charge limit", 50, 100, "%"),
    "sleep_delay": ("Night clock delay", 0, 86400, "s"),
    "off_delay": ("Backlight off delay", 0, 86400, "s"),
    "night_level": ("Dark room night brightness", 1, 100, "%"),
    "brightness_limit": ("Maximum brightness", 1, 100, "%"),
}


class Setting(KioskEntity, NumberEntity):
    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.BOX
    _attr_native_step = 1

    def __init__(self, tablet, key, spec):
        name, self._attr_native_min_value, self._attr_native_max_value, self._attr_native_unit_of_measurement = spec
        super().__init__(tablet, key, name)

    @property
    def available(self):
        return super().available and self.key in self.coordinator.data

    @property
    def native_value(self):
        return self.coordinator.data.get(self.key)

    async def async_set_native_value(self, value):
        await self.coordinator.command(self.key, int(value))
        entry = self.coordinator.entry
        self.hass.config_entries.async_update_entry(entry, options={**entry.options, self.key: int(value)})


async def async_setup_entry(hass, entry, async_add_entities):
    tablet = entry.runtime_data
    added = set()

    def discover():
        pending = [k for k in SETTINGS if k not in added and k in tablet.data]
        if pending:
            added.update(pending)
            async_add_entities([Setting(tablet, k, SETTINGS[k]) for k in pending])

    entry.async_on_unload(tablet.async_add_listener(discover))
    discover()
