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
from miio import Device, DeviceException

from .const import (
    CONF_AUTO_MIDNIGHT_MODE,
    CONF_MODEL,
    DOMAIN,
    SUPPORTED_MODELS,
)

_LOGGER = logging.getLogger(__name__)

STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): str,
        vol.Required(CONF_TOKEN): vol.All(str, vol.Length(min=32, max=32)),
        vol.Optional(CONF_AUTO_MIDNIGHT_MODE, default=True): bool,
    }
)

STEP_RECONFIGURE_DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_HOST): str,
        vol.Required(CONF_TOKEN): vol.All(str, vol.Length(min=32, max=32)),
    }
)


class CannotConnect(Exception):
    """Error to indicate the device cannot be reached."""


class UnsupportedModel(Exception):
    """Error to indicate the detected model is not supported."""


class UnknownError(Exception):
    """Error to indicate an unexpected failure."""


async def _async_validate(hass: HomeAssistant, host: str, token: str):
    """Connect to the device and return its info."""
    try:
        device = Device(host, token)
        device_info = await hass.async_add_executor_job(device.info)
    except DeviceException as err:
        raise CannotConnect from err
    except Exception as err:  # noqa: BLE001
        _LOGGER.exception("Unexpected error while connecting to %s", host)
        raise UnknownError from err

    if device_info.model not in SUPPORTED_MODELS:
        raise UnsupportedModel

    return device_info


def _entry_data(host: str, token: str, device_info) -> dict[str, Any]:
    """Build the config entry data from a validated device."""
    return {
        CONF_HOST: host,
        CONF_TOKEN: token,
        CONF_MODEL: device_info.model,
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

            try:
                device_info = await _async_validate(self.hass, host, token)
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except UnsupportedModel:
                errors["base"] = "unsupported_model"
            except UnknownError:
                errors["base"] = "unknown"
            else:
                await self.async_set_unique_id(
                    f"{device_info.model}-{device_info.mac_address}"
                )
                self._abort_if_unique_id_configured()

                name = device_info.model
                return self.async_create_entry(
                    title=name,
                    data=_entry_data(host, token, device_info),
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

    async def async_step_import(self, import_data: dict[str, Any]) -> ConfigFlowResult:
        """Import a legacy YAML configuration."""
        host = import_data[CONF_HOST]
        token = import_data[CONF_TOKEN]

        # Already imported: don't contact the lamp, it may be powered off.
        # The token also matches entries whose host was changed through
        # reconfigure while the YAML block still has the old address.
        self._async_abort_entries_match({CONF_HOST: host})
        self._async_abort_entries_match({CONF_TOKEN: token})

        try:
            device_info = await _async_validate(self.hass, host, token)
        except CannotConnect:
            return self.async_abort(reason="cannot_connect")
        except UnsupportedModel:
            return self.async_abort(reason="unsupported_model")
        except UnknownError:
            return self.async_abort(reason="unknown")

        await self.async_set_unique_id(f"{device_info.model}-{device_info.mac_address}")
        self._abort_if_unique_id_configured()

        name = import_data.get(CONF_NAME) or device_info.model
        return self.async_create_entry(
            title=name,
            data=_entry_data(host, token, device_info),
            options={
                CONF_AUTO_MIDNIGHT_MODE: import_data.get(CONF_AUTO_MIDNIGHT_MODE, True)
            },
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle reconfiguration of the connection data."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}

        if user_input is not None:
            host = user_input[CONF_HOST]
            token = user_input[CONF_TOKEN]

            try:
                device_info = await _async_validate(self.hass, host, token)
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except UnsupportedModel:
                errors["base"] = "unsupported_model"
            except UnknownError:
                errors["base"] = "unknown"
            else:
                await self.async_set_unique_id(
                    f"{device_info.model}-{device_info.mac_address}"
                )
                self._abort_if_unique_id_mismatch(reason="different_device")
                return self.async_update_reload_and_abort(
                    entry,
                    data_updates={
                        CONF_HOST: host,
                        CONF_TOKEN: token,
                    },
                )

        return self.async_show_form(
            step_id="reconfigure",
            data_schema=STEP_RECONFIGURE_DATA_SCHEMA,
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
