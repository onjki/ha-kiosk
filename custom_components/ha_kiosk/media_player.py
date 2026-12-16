"""Playback over the paired tablet connection."""
from homeassistant.components import media_source
from homeassistant.components.media_player import (
    MediaPlayerDeviceClass, MediaPlayerEntity, MediaPlayerEntityFeature,
    MediaPlayerState, async_process_play_media_url,
)
from .entity import KioskEntity


class Speaker(KioskEntity, MediaPlayerEntity):
    _attr_device_class = MediaPlayerDeviceClass.SPEAKER
    _attr_supported_features = (
        MediaPlayerEntityFeature.PLAY_MEDIA | MediaPlayerEntityFeature.STOP
        | MediaPlayerEntityFeature.VOLUME_SET | MediaPlayerEntityFeature.BROWSE_MEDIA
    )

    @property
    def available(self):
        return super().available and self.coordinator.data.get("speaker_available", False)

    @property
    def state(self):
        return MediaPlayerState.PLAYING if self.coordinator.data.get("speaker_playing") else MediaPlayerState.IDLE

    @property
    def volume_level(self):
        return self.coordinator.data.get("speaker_volume")

    async def async_set_volume_level(self, volume):
        await self.coordinator.command("speaker_volume", volume)

    async def async_media_stop(self):
        await self.coordinator.command("speaker_stop")

    async def async_browse_media(self, media_content_type=None, media_content_id=None):
        return await media_source.async_browse_media(
            self.hass, media_content_id,
            content_filter=lambda item: (item.media_content_type or "").startswith("audio/"),
        )

    async def async_play_media(self, media_type, media_id, **kwargs):
        if media_source.is_media_source_id(media_id):
            resolved = await media_source.async_resolve_media(self.hass, media_id, self.entity_id)
            media_id = resolved.url
        url = async_process_play_media_url(self.hass, media_id)
        await self.coordinator.command("speaker_play", url)


async def async_setup_entry(hass, entry, async_add_entities):
    async_add_entities([Speaker(entry.runtime_data, "speaker", "Speaker")])
