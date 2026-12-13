"""The Yardstick integration: your Yarbo in Home Assistant, through Yardstick.

Two kinds of Yardstick feed it. An installed Yardstick runs on your own network,
so the hop Home Assistant makes is local; Yardstick itself reaches the robot
through the owner's Yarbo account, since a Yarbo firmware update in September
2026 closed the robot's local broker. Yardstick Anywhere is reached over the
internet with a key the owner makes in its Settings, and offers the job
controls only: no lights, camera or attachment settings.
"""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_PORT, Platform
from homeassistant.core import HomeAssistant

from .const import CONF_KEY, CONF_URL, is_anywhere
from .coordinator import YardstickCoordinator

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.LAWN_MOWER,
    Platform.BUTTON,
    Platform.SWITCH,
    Platform.NUMBER,
    Platform.SELECT,
]
# Lights, camera and the attachment numbers need a Yardstick on the home
# network; Yardstick Anywhere refuses them, so it does not offer them.
ANYWHERE_PLATFORMS: list[Platform] = [
    p for p in PLATFORMS if p not in (Platform.SWITCH, Platform.NUMBER)]

type YardstickConfigEntry = ConfigEntry[YardstickCoordinator]


def platforms_for(entry: YardstickConfigEntry) -> list[Platform]:
    return ANYWHERE_PLATFORMS if is_anywhere(entry.data) else PLATFORMS


async def async_setup_entry(hass: HomeAssistant, entry: YardstickConfigEntry) -> bool:
    if is_anywhere(entry.data):
        coordinator = YardstickCoordinator(
            hass, entry, url=entry.data[CONF_URL], key=entry.data[CONF_KEY])
    else:
        coordinator = YardstickCoordinator(
            hass, entry, entry.data[CONF_HOST], entry.data[CONF_PORT])
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, platforms_for(entry))
    return True


async def async_unload_entry(hass: HomeAssistant, entry: YardstickConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, platforms_for(entry))
