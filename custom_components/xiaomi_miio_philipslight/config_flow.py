"""Config flow for the Xiaomi Philips Light integration."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol
from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
    OptionsFlowWithReload,
)
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_TOKEN
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.selector import (
    SelectOptionDict,
    SelectSelector,
    SelectSelectorConfig,
)
from miio import Device, DeviceException

from .const import (
    CONF_AUTO_MIDNIGHT_MODE,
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
        vol.Optional(CONF_AUTO_MIDNIGHT_MODE, default=True): bool,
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


def _entry_data(host: str, token: str, name: str, device_info) -> dict[str, Any]:
    """Build the config entry data from a validated device."""
    return {
        CONF_HOST: host,
        CONF_TOKEN: token,
        CONF_NAME: name,
        CONF_MODEL: device_info.model,
        CONF_MAC: device_info.mac_address,
        CONF_FIRMWARE: device_info.firmware_version,
    }


class XiaomiPhilipsLightConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Xiaomi Philips Light."""

    VERSION = 1

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        """Return the options flow."""
        return XiaomiPhilipsOptionsFlow()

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
                data = _entry_data(host, token, name, device_info)
                return self.async_create_entry(
                    title=name,
                    data=data,
                    options={
                        CONF_AUTO_MIDNIGHT_MODE: user_input.get(
                            CONF_AUTO_MIDNIGHT_MODE, True
                        )
                    },
                )

        return self.async_show_form(
            step_id="user",
            data_schema=STEP_USER_DATA_SCHEMA,
            errors=errors,
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle reconfiguration of host, token or name."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}

        if user_input is not None:
            host = user_input[CONF_HOST]
            token = user_input[CONF_TOKEN]

            try:
                device_info = await _async_validate(self.hass, host, token, None)
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except UnsupportedModel:
                errors["base"] = "unsupported_model"
            else:
                if entry.unique_id and entry.unique_id != (
                    f"{device_info.model}-{device_info.mac_address}"
                ):
                    return self.async_abort(reason="different_device")

                name = user_input.get(CONF_NAME) or device_info.model
                return self.async_update_reload_and_abort(
                    entry,
                    title=name,
                    data_updates=_entry_data(host, token, name, device_info),
                    options={
                        **entry.options,
                        CONF_AUTO_MIDNIGHT_MODE: user_input.get(
                            CONF_AUTO_MIDNIGHT_MODE, True
                        ),
                    },
                )

        auto_midnight_mode = entry.options.get(
            CONF_AUTO_MIDNIGHT_MODE,
            entry.data.get(CONF_AUTO_MIDNIGHT_MODE, True),
        )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_HOST, default=entry.data.get(CONF_HOST)): str,
                    vol.Required(CONF_TOKEN): vol.All(
                        str, vol.Length(min=32, max=32)
                    ),
                    vol.Optional(
                        CONF_NAME, default=entry.data.get(CONF_NAME) or ""
                    ): str,
                    vol.Optional(
                        CONF_AUTO_MIDNIGHT_MODE, default=auto_midnight_mode
                    ): bool,
                }
            ),
            errors=errors,
        )


class XiaomiPhilipsOptionsFlow(OptionsFlowWithReload):
    """Options for a configured lamp."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the options."""
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        auto_midnight_mode = self.config_entry.options.get(
            CONF_AUTO_MIDNIGHT_MODE,
            self.config_entry.data.get(CONF_AUTO_MIDNIGHT_MODE, True),
        )
        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(
                {
                    vol.Optional(
                        CONF_AUTO_MIDNIGHT_MODE, default=auto_midnight_mode
                    ): bool,
                }
            ),
        )
