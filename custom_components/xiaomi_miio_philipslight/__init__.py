"""The Xiaomi Philips Lights integration."""

from __future__ import annotations

import logging
from typing import TypeAlias

import homeassistant.helpers.config_validation as cv
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_HOST, CONF_TOKEN, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryError, ConfigEntryNotReady
from homeassistant.helpers.device_registry import DeviceInfo
from miio import Device, DeviceException

from .const import CONF_MODEL, DATA_KEY, DOMAIN, SUPPORTED_MODELS
from .services import async_setup_services

_LOGGER = logging.getLogger(__name__)

CONFIG_SCHEMA = cv.platform_only_config_schema(DOMAIN)

PLATFORMS = [Platform.LIGHT]

XiaomiPhilipsConfigEntry: TypeAlias = ConfigEntry[DeviceInfo]


async def async_setup(hass: HomeAssistant, config) -> bool:
    """Register the integration services once."""
    async_setup_services(hass)
    return True


async def async_setup_entry(
    hass: HomeAssistant, entry: XiaomiPhilipsConfigEntry
) -> bool:
    """Set up Xiaomi Philips Lights from a config entry."""
    host = entry.data[CONF_HOST]
    token = entry.data[CONF_TOKEN]
    try:
        device_info = await hass.async_add_executor_job(Device(host, token).info)
    except DeviceException as err:
        raise ConfigEntryNotReady(
            f"Unable to connect to the Xiaomi Philips lamp at {host}"
        ) from err

    model = entry.data[CONF_MODEL]
    if model not in SUPPORTED_MODELS:
        raise ConfigEntryError(f"Unsupported device model: {model}")
    if device_info.model != model:
        raise ConfigEntryError(
            f"Configured model {model} does not match detected model {device_info.model}"
        )

    entry.runtime_data = device_info
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(
    hass: HomeAssistant, entry: XiaomiPhilipsConfigEntry
) -> bool:
    """Unload a config entry."""
    entities = hass.data.get(DATA_KEY)
    if entities is not None:
        hass.data[DATA_KEY] = [
            e for e in entities if e.platform.config_entry is not entry
        ]
        if not hass.data[DATA_KEY]:
            hass.data.pop(DATA_KEY, None)
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
