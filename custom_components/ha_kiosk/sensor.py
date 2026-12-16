from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.const import EntityCategory
from .entity import KioskEntity

# name, device class, native unit
INTERFACES = {"audio_outputs": "Audio playback interfaces",
              "audio_inputs": "Audio capture interfaces", "video_interfaces": "Video interfaces"}
SENSORS = {
    **{key: (name, None, None) for key, name in INTERFACES.items()},
    "browser_rss": ("Browser memory (summed RSS)", "data_size", "MiB"),
    "dashboard_config": ("Dashboard configuration", None, None),
    "dashboard": ("Dashboard health", None, None),
    "wifi_link": ("Wi-Fi link", None, None),
    "recoveries": ("Browser restarts requested", None, None),
    "charge_support": ("Charge control", None, None),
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
    "update_status": ("Update status", None, None),
    "version": ("Agent version", None, None),
}


class Reading(KioskEntity, SensorEntity):
    def __init__(self, tablet, key, description):
        name, device_class, unit = description
        super().__init__(tablet, key, name)
        if key in INTERFACES or key in ("dashboard_config", "browser_rss", "dashboard", "wifi_link", "recoveries", "charge_support", "version", "temperature", "signal", "frequency", "available", "uptime", "update_status", "health"):
            self._attr_entity_category = EntityCategory.DIAGNOSTIC
        if key in ("voltage", "frequency", "available", "idle_s", "uptime"):
            self._attr_suggested_display_precision = 3 if key == "voltage" else 0
        self._attr_device_class = device_class
        self._attr_native_unit_of_measurement = unit
        if key == "uptime":
            self._attr_suggested_unit_of_measurement = "d"
            self._attr_suggested_display_precision = 2
        if unit and device_class != "duration":
            self._attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def available(self):
        return self.coordinator.last_update_success and self.native_value is not None

    @property
    def extra_state_attributes(self):
        if self.key in INTERFACES:
            return {"device_nodes": self.coordinator.data.get(self.key + "_nodes", [])}
        if self.key == "dashboard":
            return {"recent_events": self.coordinator.data.get("events", [])}
        return None

    @property
    def native_value(self):
        value = self.coordinator.data.get(self.key)
        return round(value) if self.key == "idle_s" and value is not None else value


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities(Reading(entry.runtime_data, k, v) for k, v in SENSORS.items())
