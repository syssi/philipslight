"""Services for the Xiaomi Philips Lights integration."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

import voluptuous as vol
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.service import async_register_platform_entity_service

from .const import DOMAIN

SERVICE_SET_SCENE = "light_set_scene"
SERVICE_SET_DELAYED_TURN_OFF = "light_set_delayed_turn_off"
SERVICE_REMINDER_ON = "light_reminder_on"
SERVICE_REMINDER_OFF = "light_reminder_off"
SERVICE_NIGHT_LIGHT_MODE_ON = "light_night_light_mode_on"
SERVICE_NIGHT_LIGHT_MODE_OFF = "light_night_light_mode_off"
SERVICE_EYECARE_MODE_ON = "light_eyecare_mode_on"
SERVICE_EYECARE_MODE_OFF = "light_eyecare_mode_off"

ATTR_SCENE = "scene"
ATTR_TIME_PERIOD = "time_period"

SCHEMA_SET_SCENE = {
    vol.Required(ATTR_SCENE): vol.All(vol.Coerce(int), vol.Range(min=1, max=6))
}
SCHEMA_SET_DELAYED_TURN_OFF = {
    vol.Required(ATTR_TIME_PERIOD): vol.All(cv.time_period, cv.positive_timedelta)
}


def _async_service_method(
    method_name: str, *fields: str
) -> Callable[[Any, ServiceCall], Awaitable[None]]:
    """Return a handler calling the method on the targeted entities.

    Entities that do not implement the method raise an explicit error.
    """

    async def _service_handler(entity: Any, service_call: ServiceCall) -> None:
        method = getattr(entity, method_name, None)
        if method is None:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="service_not_supported",
                translation_placeholders={"service": service_call.service},
            )
        if fields:
            await method(*(service_call.data[field] for field in fields))
        else:
            await method()

    return _service_handler


SERVICE_TO_METHOD: dict[str, tuple[Callable[..., Any], dict | None]] = {
    SERVICE_SET_DELAYED_TURN_OFF: (
        _async_service_method("async_set_delayed_turn_off", ATTR_TIME_PERIOD),
        SCHEMA_SET_DELAYED_TURN_OFF,
    ),
    SERVICE_SET_SCENE: (
        _async_service_method("async_set_scene", ATTR_SCENE),
        SCHEMA_SET_SCENE,
    ),
    SERVICE_REMINDER_ON: (_async_service_method("async_reminder_on"), None),
    SERVICE_REMINDER_OFF: (_async_service_method("async_reminder_off"), None),
    SERVICE_NIGHT_LIGHT_MODE_ON: (
        _async_service_method("async_night_light_mode_on"),
        None,
    ),
    SERVICE_NIGHT_LIGHT_MODE_OFF: (
        _async_service_method("async_night_light_mode_off"),
        None,
    ),
    SERVICE_EYECARE_MODE_ON: (_async_service_method("async_eyecare_mode_on"), None),
    SERVICE_EYECARE_MODE_OFF: (_async_service_method("async_eyecare_mode_off"), None),
}


def async_setup_services(hass: HomeAssistant) -> None:
    """Register the integration services once."""
    if hass.services.has_service(DOMAIN, SERVICE_SET_SCENE):
        return

    for service, (method, schema) in SERVICE_TO_METHOD.items():
        async_register_platform_entity_service(
            hass,
            DOMAIN,
            service,
            entity_domain="light",
            func=method,
            schema=schema,
        )
