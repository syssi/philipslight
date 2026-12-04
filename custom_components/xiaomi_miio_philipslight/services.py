"""Services for the Xiaomi Philips Lights integration."""

from __future__ import annotations

import asyncio

import voluptuous as vol
from homeassistant.const import (
    ATTR_AREA_ID,
    ATTR_DEVICE_ID,
    ATTR_ENTITY_ID,
    ATTR_LABEL_ID,
)
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv
from homeassistant.helpers.service import async_extract_entities

from .const import DATA_KEY, DOMAIN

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

TARGET_KEYS = {ATTR_ENTITY_ID, ATTR_DEVICE_ID, ATTR_AREA_ID, ATTR_LABEL_ID}

SCHEMA_SET_SCENE = cv.make_entity_service_schema(
    {vol.Required(ATTR_SCENE): vol.All(vol.Coerce(int), vol.Range(min=1, max=6))}
)
SCHEMA_SET_DELAYED_TURN_OFF = cv.make_entity_service_schema(
    {vol.Required(ATTR_TIME_PERIOD): vol.All(cv.time_period, cv.positive_timedelta)}
)


def _async_service_handler(
    hass: HomeAssistant, method_name: str, fields: tuple[str, ...]
):
    """Return a handler dispatching the service to the targeted entities."""

    async def handler(service_call: ServiceCall) -> None:
        entities = hass.data.get(DATA_KEY, [])
        target = await async_extract_entities(entities, service_call)
        if not target:
            # async_extract_entities drops unavailable lamps.
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="no_available_lamp",
                translation_placeholders={"service": service_call.service},
            )
        params = {k: v for k, v in service_call.data.items() if k not in TARGET_KEYS}
        handled = []
        for entity in target:
            method = getattr(entity, method_name, None)
            if method is None:
                continue
            handled.append(entity)
            if fields:
                await method(*(params[f] for f in fields))
            else:
                await method()
        if not handled:
            raise ServiceValidationError(
                translation_domain=DOMAIN,
                translation_key="service_not_supported",
                translation_placeholders={"service": service_call.service},
            )

        # Refresh the targeted lamps so the new state shows up immediately.
        await asyncio.gather(*(e.async_update_ha_state(True) for e in handled))

    return handler


SERVICE_TO_METHOD: dict[str, tuple[str, tuple[str, ...], vol.Schema | None]] = {
    SERVICE_SET_DELAYED_TURN_OFF: (
        "async_set_delayed_turn_off",
        (ATTR_TIME_PERIOD,),
        SCHEMA_SET_DELAYED_TURN_OFF,
    ),
    SERVICE_SET_SCENE: ("async_set_scene", (ATTR_SCENE,), SCHEMA_SET_SCENE),
    SERVICE_REMINDER_ON: ("async_reminder_on", (), None),
    SERVICE_REMINDER_OFF: ("async_reminder_off", (), None),
    SERVICE_NIGHT_LIGHT_MODE_ON: ("async_night_light_mode_on", (), None),
    SERVICE_NIGHT_LIGHT_MODE_OFF: ("async_night_light_mode_off", (), None),
    SERVICE_EYECARE_MODE_ON: ("async_eyecare_mode_on", (), None),
    SERVICE_EYECARE_MODE_OFF: ("async_eyecare_mode_off", (), None),
}


def async_setup_services(hass: HomeAssistant) -> None:
    """Register the integration services once."""
    if hass.services.has_service(DOMAIN, SERVICE_SET_SCENE):
        return

    for service, (method_name, fields, schema) in SERVICE_TO_METHOD.items():
        hass.services.async_register(
            DOMAIN,
            service,
            _async_service_handler(hass, method_name, fields),
            schema=schema,
        )
