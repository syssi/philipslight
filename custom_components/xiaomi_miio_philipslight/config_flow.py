"""Config flow for the Xiaomi Philips Light integration."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_TOKEN
from homeassistant.core import HomeAssistant
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
)
from miio import Device, DeviceException

from .const import (
    CONF_FIRMWARE,
    CONF_MAC,
    CONF_MODEL,
    DOMAIN,
    SUPPORTED_MODELS,
)

_LOGGER = logging.getLogger(__name__)

AUTO_MODEL = ""

MODEL_SELECTOR = SelectSelector(
    SelectSelectorConfig(
        options=[
            SelectOptionDict(value=AUTO_MODEL, label="Auto-detect"),
            *[SelectOptionDict(value=model, label=model) for model in SUPPORTED_MODELS],
        ]
    )
)

STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): str,
        vol.Required(CONF_TOKEN): vol.All(str, vol.Length(min=32, max=32)),
        vol.Optional(CONF_NAME): str,
        vol.Optional(CONF_MODEL, default=AUTO_MODEL): MODEL_SELECTOR,
    }
)


class CannotConnect(Exception):
    """Error to indicate the device cannot be reached."""


class ModelMismatch(Exception):
    """Error to indicate the selected model differs from the device."""


class UnsupportedModel(Exception):
    """Error to indicate the detected model is not supported."""


async def _async_validate(
    hass: HomeAssistant, host: str, token: str, model: str | None
):
    """Connect to the device and return its info."""
    try:
        device = Device(host, token)
        device_info = await hass.async_add_executor_job(device.info)
    except DeviceException as err:
        raise CannotConnect from err
    except Exception as err:  # noqa: BLE001
        _LOGGER.debug("Unexpected error connecting to %s: %s", host, err)
        raise CannotConnect from err

    if model and model != device_info.model:
        raise ModelMismatch

    if device_info.model not in SUPPORTED_MODELS:
        raise UnsupportedModel

    return device_info


class XiaomiPhilipsLightConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Xiaomi Philips Light."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            host = user_input[CONF_HOST]
            token = user_input[CONF_TOKEN]
            requested_model = user_input.get(CONF_MODEL) or None

            try:
                device_info = await _async_validate(
                    self.hass, host, token, requested_model
                )
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except ModelMismatch:
                errors["base"] = "model_mismatch"
            except UnsupportedModel:
                errors["base"] = "unsupported_model"
            else:
                await self.async_set_unique_id(
                    f"{device_info.model}-{device_info.mac_address}"
                )
                self._abort_if_unique_id_configured()

                name = user_input.get(CONF_NAME) or device_info.model
                return self.async_create_entry(
                    title=name,
                    data={
                        CONF_HOST: host,
                        CONF_TOKEN: token,
                        CONF_NAME: name,
                        CONF_MODEL: device_info.model,
                        CONF_MAC: device_info.mac_address,
                        CONF_FIRMWARE: device_info.firmware_version,
                    },
                )

        return self.async_show_form(
            step_id="user",
            data_schema=STEP_USER_DATA_SCHEMA,
            errors=errors,
        )
