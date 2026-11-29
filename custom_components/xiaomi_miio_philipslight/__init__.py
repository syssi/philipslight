"""The Xiaomi Philips Light integration."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST
from homeassistant.core import HomeAssistant

from .const import DATA_KEY, DOMAIN, SERVICES

PLATFORMS = ["light"]


async def async_setup_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Set up Xiaomi Philips Light from a config entry."""
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Unload a config entry."""
    unloaded = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unloaded:
        hosts = hass.data.get(DATA_KEY)
        if isinstance(hosts, dict):
            hosts.pop(entry.data.get(CONF_HOST), None)
            if not hosts:
                hass.data.pop(DATA_KEY, None)
                for service in SERVICES:
                    if hass.services.has_service(DOMAIN, service):
                        hass.services.async_remove(DOMAIN, service)
    return unloaded
