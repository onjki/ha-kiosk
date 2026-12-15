from homeassistant.components.sensor import SensorEntity, SensorStateClass
from .entity import KioskEntity

# name, device class, native unit
SENSORS = {
    "battery": ("Battery", "battery", "%"),
    "voltage": ("Battery voltage", "voltage", "V"),
    "current": ("Battery current", "current", "mA"),
    "health": ("Battery health", None, None),
    "status": ("Charging status", None, None),
    "temperature": ("CPU temperature", "temperature", "°C"),
    "frequency": ("CPU frequency", "frequency", "MHz"),
    "available": ("Available memory", "data_size", "MiB"),
    "signal": ("Wi-Fi signal", "signal_strength", "dBm"),
    "uptime": ("Uptime", "duration", "s"),
    "lux": ("Illuminance", "illuminance", "lx"),
    "state": ("Display state", None, None),
    "idle_s": ("Time since interaction", "duration", "s"),
    "backlight_pct": ("Backlight", None, "%"),
    "version": ("Agent version", None, None),
}


class Reading(KioskEntity, SensorEntity):
    def __init__(self, tablet, key, description):
        name, device_class, unit = description
        super().__init__(tablet, key, name)
        self._attr_device_class = device_class
        self._attr_native_unit_of_measurement = unit
        if unit and device_class != "duration":
            self._attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def available(self):
        return self.coordinator.last_update_success and self.native_value is not None

    @property
    def native_value(self):
        value = self.coordinator.data.get(self.key)
        return round(value) if self.key == "idle_s" and value is not None else value


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(Reading(entry.runtime_data, k, v) for k, v in SENSORS.items())
