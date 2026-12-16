from homeassistant.components.light import ATTR_BRIGHTNESS, ColorMode, LightEntity
from .entity import KioskEntity


class Display(KioskEntity, LightEntity):
    async def async_show_overlay(self, message, duration=10, camera=""):
        from homeassistant.exceptions import HomeAssistantError
        if not self.coordinator.data.get("overlay_supported"):
            raise HomeAssistantError("Update tablet software to 0.7.0 for overlays")
        await self.coordinator.command("overlay", dict(message=message, duration=duration, camera=camera))

    _attr_color_mode = ColorMode.BRIGHTNESS
    _attr_supported_color_modes = {ColorMode.BRIGHTNESS}

    @property
    def is_on(self):
        return self.coordinator.data.get("state") != "off"

    @property
    def brightness(self):
        pct = self.coordinator.data.get("backlight_pct")
        return round(pct * 255 / 100) if pct is not None else None

    async def async_turn_on(self, **kwargs):
        if ATTR_BRIGHTNESS in kwargs:
            value = kwargs[ATTR_BRIGHTNESS]
            if value == 0:
                return await self.async_turn_off()
            await self.coordinator.command("brightness", max(1, round(value * 100 / 255)))
        else:
            await self.coordinator.command("wake")

    async def async_turn_off(self, **kwargs):
        await self.coordinator.command("off")


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([Display(entry.runtime_data, "display", "Display")])
