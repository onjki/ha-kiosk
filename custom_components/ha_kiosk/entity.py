from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity
from . import DOMAIN


class KioskEntity(CoordinatorEntity):
    _attr_has_entity_name = True

    def __init__(self, tablet, key, name):
        super().__init__(tablet)
        self.key = key
        self._attr_name = name
        self._attr_unique_id = f"{tablet.entry.unique_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, tablet.entry.unique_id)},
            name=tablet.data["hostname"], model=tablet.data.get("model") or "Alpine tablet",
            sw_version=tablet.data.get("version"),
        )

    @property
    def available(self):
        return super().available and self.coordinator.data.get("state") is not None
