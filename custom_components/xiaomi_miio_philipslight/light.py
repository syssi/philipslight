"""Support for Xiaomi Philips Lights."""

import asyncio
import datetime
import logging
from datetime import timedelta
from functools import partial
from math import ceil

import homeassistant.helpers.config_validation as cv
import voluptuous as vol
from homeassistant.components.light import (
    ATTR_BRIGHTNESS,
    ATTR_COLOR_TEMP_KELVIN,
    ATTR_HS_COLOR,
    PLATFORM_SCHEMA,
    ColorMode,
    LightEntity,
)
from homeassistant.config_entries import SOURCE_IMPORT
from homeassistant.const import CONF_HOST, CONF_NAME, CONF_TOKEN
from homeassistant.core import DOMAIN as HOMEASSISTANT_DOMAIN
from homeassistant.data_entry_flow import FlowResultType
from homeassistant.exceptions import PlatformNotReady, ServiceValidationError
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.device_registry import CONNECTION_NETWORK_MAC, DeviceInfo
from homeassistant.util import color, dt
from miio import (
    Ceil,
    Device,
    DeviceError,
    DeviceException,
    PhilipsBulb,
    PhilipsEyecare,
    PhilipsMoonlight,
)

from .const import (
    CONF_AUTO_MIDNIGHT_MODE,
    CONF_MODEL,
    DATA_KEY,
    DOMAIN,
    SUPPORTED_MODELS,
)

_LOGGER = logging.getLogger(__name__)

DEFAULT_NAME = "Xiaomi Philips Light"

PLATFORM_SCHEMA = PLATFORM_SCHEMA.extend(
    {
        vol.Required(CONF_HOST): cv.string,
        vol.Required(CONF_TOKEN): vol.All(cv.string, vol.Length(min=32, max=32)),
        vol.Optional(CONF_NAME, default=DEFAULT_NAME): cv.string,
        vol.Optional(CONF_MODEL): vol.In(SUPPORTED_MODELS),
        vol.Optional(CONF_AUTO_MIDNIGHT_MODE, default=True): cv.boolean,
    }
)

# The light does not accept cct values < 1
CCT_MIN = 1
CCT_MAX = 100
COLOR_TEMP_PENDING_TIMEOUT_SECONDS = 60
COLOR_TEMP_CONFIRM_TOLERANCE_CCT = 1

DELAYED_TURN_OFF_MAX_DEVIATION_SECONDS = 4
DELAYED_TURN_OFF_MAX_DEVIATION_MINUTES = 1

SUCCESS = ["ok"]
ATTR_MODEL = "model"
ATTR_SCENE = "scene"
ATTR_DELAYED_TURN_OFF = "delayed_turn_off"
ATTR_TIME_PERIOD = "time_period"
ATTR_NIGHT_LIGHT_MODE = "night_light_mode"
ATTR_AUTOMATIC_COLOR_TEMPERATURE = "automatic_color_temperature"
ATTR_REMINDER = "reminder"
ATTR_EYECARE_MODE = "eyecare_mode"

# Moonlight
ATTR_SLEEP_ASSISTANT = "sleep_assistant"
ATTR_SLEEP_OFF_TIME = "sleep_off_time"
ATTR_TOTAL_ASSISTANT_SLEEP_TIME = "total_assistant_sleep_time"
ATTR_BRAND_SLEEP = "brand_sleep"
ATTR_BRAND = "brand"

# Which miio wrapper class talks to the device over the network.
MODEL_TO_DEVICE_CLASS = {
    "philips.light.sread1": PhilipsEyecare,
    "philips.light.sread2": PhilipsEyecare,
    "philips.light.ceiling": Ceil,
    "philips.light.zyceiling": Ceil,
    "philips.light.moonlight": PhilipsMoonlight,
    "philips.light.bulb": PhilipsBulb,
    "philips.light.candle": PhilipsBulb,
    "philips.light.candle2": PhilipsBulb,
    "philips.light.downlight": PhilipsBulb,
    "philips.light.mono1": PhilipsBulb,
    "philips.light.hbulb": PhilipsBulb,
}

EYECARE_MODELS = {"philips.light.sread1", "philips.light.sread2"}
CEILING_MODELS = {"philips.light.ceiling", "philips.light.zyceiling"}
BULB_MODELS = {
    "philips.light.bulb",
    "philips.light.candle",
    "philips.light.candle2",
    "philips.light.downlight",
}
GENERIC_MODELS = {"philips.light.mono1", "philips.light.hbulb"}


def _async_create_light_entities(
    hass, host, token, name, model, unique_id, auto_midnight_mode, device_info=None
):
    """Build the light entities for a model."""
    light = MODEL_TO_DEVICE_CLASS[model](host, token)
    devices = []

    if model in EYECARE_MODELS:
        devices.append(
            XiaomiPhilipsEyecareLamp(
                name, light, model, unique_id, device_info=device_info
            )
        )
        devices.append(
            XiaomiPhilipsEyecareLampAmbientLight(
                name, light, model, unique_id, device_info=device_info
            )
        )
    elif model in CEILING_MODELS:
        devices.append(
            XiaomiPhilipsCeilingLamp(
                name, light, model, unique_id, device_info=device_info
            )
        )
    elif model == "philips.light.moonlight":
        devices.append(
            XiaomiPhilipsMoonlightLamp(
                name,
                light,
                model,
                unique_id,
                auto_midnight_mode,
                device_info=device_info,
            )
        )
    elif model in BULB_MODELS:
        devices.append(
            XiaomiPhilipsBulb(name, light, model, unique_id, device_info=device_info)
        )
    elif model in GENERIC_MODELS:
        devices.append(
            XiaomiPhilipsGenericLight(
                name, light, model, unique_id, device_info=device_info
            )
        )

    hass.data.setdefault(DATA_KEY, []).extend(devices)
    return devices


def _build_device_info(model, name, unique_id, miio_device_info) -> DeviceInfo:
    """Build the device registry information for a lamp."""
    mac_address = getattr(miio_device_info, "mac_address", None)
    return DeviceInfo(
        identifiers={(DOMAIN, unique_id)},
        connections={(CONNECTION_NETWORK_MAC, mac_address)} if mac_address else set(),
        manufacturer="Xiaomi",
        model=model,
        name=name,
        sw_version=getattr(miio_device_info, "firmware_version", None),
    )


async def async_setup_entry(hass, entry, async_add_entities):
    """Set up the light platform from a config entry."""
    data = entry.data
    host = data[CONF_HOST]
    token = data[CONF_TOKEN]
    model = data[CONF_MODEL]
    name = entry.title or model
    unique_id = entry.unique_id
    auto_midnight_mode = entry.options.get(CONF_AUTO_MIDNIGHT_MODE, True)

    device_info = _build_device_info(model, name, unique_id, entry.runtime_data)
    devices = _async_create_light_entities(
        hass,
        host,
        token,
        name,
        model,
        unique_id,
        auto_midnight_mode,
        device_info=device_info,
    )
    async_add_entities(devices, update_before_add=True)


async def async_setup_platform(hass, config, async_add_entities, discovery_info=None):
    """Import a legacy YAML platform configuration into a config entry."""
    result = await _async_import_yaml(hass, dict(config))
    if (
        result.get("type") is FlowResultType.ABORT
        and result.get("reason") == "cannot_connect"
    ):
        raise PlatformNotReady


async def _async_import_yaml(hass, config):
    """Import one YAML lamp and raise the deprecation issues."""
    result = await hass.config_entries.flow.async_init(
        DOMAIN,
        context={"source": SOURCE_IMPORT},
        data=config,
    )

    host = config[CONF_HOST]

    if result.get("type") is FlowResultType.ABORT and result.get("reason") != (
        "already_configured"
    ):
        reason = result.get("reason")
        if reason == "cannot_connect":
            issue_id = f"deprecated_yaml_import_issue_cannot_connect_{host}"
            translation_key = "deprecated_yaml_import_issue_cannot_connect"
        else:
            issue_id = f"deprecated_yaml_import_issue_error_{host}"
            translation_key = "deprecated_yaml_import_issue_error"
        ir.async_create_issue(
            hass,
            DOMAIN,
            issue_id,
            breaks_in_ha_version="2027.6.0",
            is_fixable=False,
            issue_domain=DOMAIN,
            severity=ir.IssueSeverity.WARNING,
            translation_key=translation_key,
            translation_placeholders={
                "domain": DOMAIN,
                "integration_title": "Xiaomi Philips Lights",
                "host": host,
            },
        )
        return result

    # The import succeeded (entry created or already configured): clear any
    # earlier failure issue for this lamp, including the legacy one.
    ir.async_delete_issue(hass, DOMAIN, "deprecated_yaml_import_issue_cannot_connect")
    ir.async_delete_issue(hass, DOMAIN, "deprecated_yaml_import_issue_error")
    ir.async_delete_issue(
        hass, DOMAIN, f"deprecated_yaml_import_issue_cannot_connect_{host}"
    )
    ir.async_delete_issue(hass, DOMAIN, f"deprecated_yaml_import_issue_error_{host}")
    ir.async_delete_issue(
        hass, HOMEASSISTANT_DOMAIN, "deprecated_yaml_import_issue_cannot_connect"
    )

    ir.async_create_issue(
        hass,
        HOMEASSISTANT_DOMAIN,
        f"deprecated_yaml_{DOMAIN}",
        breaks_in_ha_version="2027.6.0",
        is_fixable=False,
        issue_domain=DOMAIN,
        severity=ir.IssueSeverity.WARNING,
        translation_key="deprecated_yaml",
        translation_placeholders={
            "domain": DOMAIN,
            "integration_title": "Xiaomi Philips Lights",
        },
    )
    return result


class XiaomiPhilipsAbstractLight(LightEntity):
    """Representation of a Abstract Xiaomi Philips Light."""

    _attr_color_mode = ColorMode.BRIGHTNESS
    _attr_supported_color_modes = {ColorMode.BRIGHTNESS}

    def __init__(self, name, light, model, unique_id, device_info=None):
        """Initialize the light device."""
        self._name = name
        self._light = light
        self._model = model
        self._unique_id = unique_id
        self._attr_device_info = device_info
        self._attr_has_entity_name = device_info is not None
        if device_info is not None:
            self._name = None

        self._brightness = None

        self._available = False
        self._state = None
        self._state_attrs = {ATTR_MODEL: self._model}

    @property
    def should_poll(self):
        """Poll the light."""
        return True

    @property
    def unique_id(self):
        """Return an unique ID."""
        return self._unique_id

    @property
    def name(self):
        """Return the name of the device if any."""
        return self._name

    @property
    def available(self):
        """Return true when state is known."""
        return self._available

    @property
    def extra_state_attributes(self):
        """Return the state attributes of the device."""
        return self._state_attrs

    @property
    def is_on(self):
        """Return true if light is on."""
        return self._state

    @property
    def brightness(self):
        """Return the brightness of this light between 0..255."""
        return self._brightness

    async def _try_command(self, mask_error, func, *args, **kwargs):
        """Call a light command handling error messages."""
        try:
            result = await self.hass.async_add_executor_job(
                partial(func, *args, **kwargs)
            )

            _LOGGER.debug("Response received from light: %s", result)

            return result == SUCCESS
        except DeviceException as exc:
            if self._available:
                _LOGGER.error(mask_error, exc)
                self._available = False

            return False

    async def async_turn_on(self, **kwargs):
        """Turn the light on."""
        if ATTR_BRIGHTNESS in kwargs:
            brightness = kwargs[ATTR_BRIGHTNESS]
            percent_brightness = ceil(100 * brightness / 255.0)

            _LOGGER.debug("Setting brightness: %s %s%%", brightness, percent_brightness)

            result = await self._try_command(
                "Setting brightness failed: %s",
                self._light.set_brightness,
                percent_brightness,
            )

            if result:
                self._brightness = brightness
        else:
            await self._try_command("Turning the light on failed.", self._light.on)

    async def async_turn_off(self, **kwargs):
        """Turn the light off."""
        await self._try_command("Turning the light off failed.", self._light.off)

    async def async_update(self):
        """Fetch state from the device."""
        try:
            state = await self.hass.async_add_executor_job(self._light.status)
        except DeviceException as ex:
            if self._available:
                self._available = False
                _LOGGER.error("Got exception while fetching the state: %s", ex)

            return

        _LOGGER.debug("Got new state: %s", state)
        self._available = True
        self._state = state.is_on
        self._brightness = ceil((255 / 100.0) * state.brightness)


class XiaomiPhilipsGenericLight(XiaomiPhilipsAbstractLight):
    """Representation of a Generic Xiaomi Philips Light."""

    def __init__(self, name, light, model, unique_id, device_info=None):
        """Initialize the light device."""
        super().__init__(name, light, model, unique_id, device_info=device_info)

        self._state_attrs.update({ATTR_SCENE: None, ATTR_DELAYED_TURN_OFF: None})

    async def async_update(self):
        """Fetch state from the device."""
        try:
            state = await self.hass.async_add_executor_job(self._light.status)
        except DeviceException as ex:
            if self._available:
                self._available = False
                _LOGGER.error("Got exception while fetching the state: %s", ex)

            return

        _LOGGER.debug("Got new state: %s", state)
        self._available = True
        self._state = state.is_on
        self._brightness = ceil((255 / 100.0) * state.brightness)

        delayed_turn_off = self.delayed_turn_off_timestamp(
            state.delay_off_countdown,
            dt.utcnow(),
            self._state_attrs[ATTR_DELAYED_TURN_OFF],
        )

        self._state_attrs.update(
            {ATTR_SCENE: state.scene, ATTR_DELAYED_TURN_OFF: delayed_turn_off}
        )

    async def async_set_scene(self, scene: int = 1):
        """Set the fixed scene."""
        await self._try_command(
            "Setting a fixed scene failed.", self._light.set_scene, scene
        )

    async def async_set_delayed_turn_off(self, time_period: timedelta):
        """Set delayed turn off."""
        await self._try_command(
            "Setting the turn off delay failed.",
            self._light.delay_off,
            time_period.total_seconds(),
        )

    @staticmethod
    def delayed_turn_off_timestamp(
        countdown: int, current: datetime, previous: datetime
    ):
        """Update the turn off timestamp only if necessary."""
        if countdown is not None and countdown > 0:
            new = current.replace(microsecond=0) + timedelta(seconds=countdown)

            if previous is None:
                return new

            lower = timedelta(seconds=-DELAYED_TURN_OFF_MAX_DEVIATION_SECONDS)
            upper = timedelta(seconds=DELAYED_TURN_OFF_MAX_DEVIATION_SECONDS)
            diff = previous - new
            if lower < diff < upper:
                return previous

            return new

        return None


class XiaomiPhilipsBulb(XiaomiPhilipsGenericLight):
    """Representation of a Xiaomi Philips Bulb."""

    _attr_color_mode = ColorMode.COLOR_TEMP
    _attr_supported_color_modes = {ColorMode.COLOR_TEMP}

    def __init__(self, name, light, model, unique_id, device_info=None):
        """Initialize the light device."""
        super().__init__(name, light, model, unique_id, device_info=device_info)

        self._color_temp = None
        self._pending_color_temp = None
        self._pending_color_temp_cct = None
        self._pending_color_temp_set_at = None
        self._pending_color_temp_token = 0
        self._color_temp_command_token = 0
        self._color_temp_command_lock = asyncio.Lock()

    @property
    def color_temp_kelvin(self):
        """Return the color temperature in Kelvin with fallback."""
        if self._color_temp is None:
            return int((self.max_color_temp_kelvin + self.min_color_temp_kelvin) / 2)
        return self._color_temp

    @property
    def min_color_temp_kelvin(self):
        """Return the warmest color_temp that this light supports."""
        return 3000

    @property
    def max_color_temp_kelvin(self):
        """Return the coldest color_temp that this light supports."""
        return 5700

    def _set_pending_color_temp(self, color_temp, color_temp_cct):
        """Optimistically keep color temperature while the device catches up."""
        self._color_temp_command_token += 1
        token = self._color_temp_command_token
        self._color_temp = color_temp
        self._pending_color_temp = color_temp
        self._pending_color_temp_cct = color_temp_cct
        self._pending_color_temp_set_at = dt.utcnow()
        self._pending_color_temp_token = token
        self.async_write_ha_state()
        return token

    def _clear_pending_color_temp(self, token=None):
        """Clear pending color temperature transition."""
        if token is not None and token != self._pending_color_temp_token:
            return
        self._pending_color_temp = None
        self._pending_color_temp_cct = None
        self._pending_color_temp_set_at = None
        self._pending_color_temp_token = 0

    async def _try_color_temp_command(self, token, mask_error, func, *args):
        """Run only the latest color temperature command."""
        async with self._color_temp_command_lock:
            if token != self._pending_color_temp_token:
                _LOGGER.debug("Skipping outdated color temperature command")
                return None
            return await self._try_command(mask_error, func, *args)

    def _update_color_temp_from_state(self, raw_color_temp):
        """Update color temperature, ignoring stale status during transitions."""
        new_color_temp = self.translate(
            raw_color_temp,
            CCT_MIN,
            CCT_MAX,
            self.min_color_temp_kelvin,
            self.max_color_temp_kelvin,
        )

        if (
            self._pending_color_temp is not None
            and self._pending_color_temp_set_at is not None
        ):
            age = (dt.utcnow() - self._pending_color_temp_set_at).total_seconds()

            if (
                self._pending_color_temp_cct is not None
                and abs(raw_color_temp - self._pending_color_temp_cct)
                <= COLOR_TEMP_CONFIRM_TOLERANCE_CCT
            ):
                self._color_temp = self._pending_color_temp
                self._clear_pending_color_temp()
                return

            if age < COLOR_TEMP_PENDING_TIMEOUT_SECONDS:
                self._color_temp = self._pending_color_temp
                return

            _LOGGER.debug(
                "Color temperature pending timeout expired. Accepting device state: %s",
                new_color_temp,
            )
            self._clear_pending_color_temp()

        self._color_temp = new_color_temp

    async def async_turn_on(self, **kwargs):
        """Turn the light on."""
        if ATTR_COLOR_TEMP_KELVIN in kwargs:
            color_temp = kwargs[ATTR_COLOR_TEMP_KELVIN]
            percent_color_temp = self.translate(
                color_temp,
                self.min_color_temp_kelvin,
                self.max_color_temp_kelvin,
                CCT_MIN,
                CCT_MAX,
            )

        if ATTR_BRIGHTNESS in kwargs:
            brightness = kwargs[ATTR_BRIGHTNESS]
            percent_brightness = ceil(100 * brightness / 255.0)

        if ATTR_BRIGHTNESS in kwargs and ATTR_COLOR_TEMP_KELVIN in kwargs:
            _LOGGER.debug(
                "Setting brightness and color temperature: "
                "%s %s%%, %s kelvin, %s%% cct",
                brightness,
                percent_brightness,
                color_temp,
                percent_color_temp,
            )

            token = self._set_pending_color_temp(color_temp, percent_color_temp)

            result = await self._try_color_temp_command(
                token,
                "Setting brightness and color temperature failed: %s bri, %s cct",
                self._light.set_brightness_and_color_temperature,
                percent_brightness,
                percent_color_temp,
            )

            if result:
                self._brightness = brightness
            elif result is False:
                self._clear_pending_color_temp(token)
                _LOGGER.debug(
                    "Color temperature command failed. Waiting for next device state update."
                )

        elif ATTR_COLOR_TEMP_KELVIN in kwargs:
            _LOGGER.debug(
                "Setting color temperature: %s kelvin, %s%% cct",
                color_temp,
                percent_color_temp,
            )

            token = self._set_pending_color_temp(color_temp, percent_color_temp)

            result = await self._try_color_temp_command(
                token,
                "Setting color temperature failed: %s cct",
                self._light.set_color_temperature,
                percent_color_temp,
            )

            if result is False:
                self._clear_pending_color_temp(token)
                _LOGGER.debug(
                    "Color temperature command failed. Waiting for next device state update."
                )

        elif ATTR_BRIGHTNESS in kwargs:
            brightness = kwargs[ATTR_BRIGHTNESS]
            percent_brightness = ceil(100 * brightness / 255.0)

            _LOGGER.debug("Setting brightness: %s %s%%", brightness, percent_brightness)

            result = await self._try_command(
                "Setting brightness failed: %s",
                self._light.set_brightness,
                percent_brightness,
            )

            if result:
                self._brightness = brightness

        else:
            await self._try_command("Turning the light on failed.", self._light.on)

    async def async_update(self):
        """Fetch state from the device."""
        try:
            state = await self.hass.async_add_executor_job(self._light.status)
        except DeviceException as ex:
            if self._available:
                self._available = False
                _LOGGER.error("Got exception while fetching the state: %s", ex)

            return

        _LOGGER.debug("Got new state: %s", state)
        self._available = True
        self._state = state.is_on
        self._brightness = ceil((255 / 100.0) * state.brightness)
        self._update_color_temp_from_state(state.color_temperature)

        delayed_turn_off = self.delayed_turn_off_timestamp(
            state.delay_off_countdown,
            dt.utcnow(),
            self._state_attrs[ATTR_DELAYED_TURN_OFF],
        )

        self._state_attrs.update(
            {ATTR_SCENE: state.scene, ATTR_DELAYED_TURN_OFF: delayed_turn_off}
        )

    @staticmethod
    def translate(value, left_min, left_max, right_min, right_max):
        """Map a value from left span to right span."""
        left_span = left_max - left_min
        right_span = right_max - right_min
        value_scaled = float(value - left_min) / float(left_span)
        return int(right_min + (value_scaled * right_span))


class XiaomiPhilipsCeilingLamp(XiaomiPhilipsBulb):
    """Representation of a Xiaomi Philips Ceiling Lamp."""

    def __init__(self, name, light, model, unique_id, device_info=None):
        """Initialize the light device."""
        super().__init__(name, light, model, unique_id, device_info=device_info)

        self._state_attrs.update(
            {ATTR_NIGHT_LIGHT_MODE: None, ATTR_AUTOMATIC_COLOR_TEMPERATURE: None}
        )

    async def async_update(self):
        """Fetch state from the device."""
        try:
            state = await self.hass.async_add_executor_job(self._light.status)
        except DeviceException as ex:
            if self._available:
                self._available = False
                _LOGGER.error("Got exception while fetching the state: %s", ex)

            return

        _LOGGER.debug("Got new state: %s", state)
        self._available = True
        self._state = state.is_on
        self._brightness = ceil((255 / 100.0) * state.brightness)
        self._update_color_temp_from_state(state.color_temperature)

        delayed_turn_off = self.delayed_turn_off_timestamp(
            state.delay_off_countdown,
            dt.utcnow(),
            self._state_attrs[ATTR_DELAYED_TURN_OFF],
        )

        self._state_attrs.update(
            {
                ATTR_SCENE: state.scene,
                ATTR_DELAYED_TURN_OFF: delayed_turn_off,
                ATTR_NIGHT_LIGHT_MODE: state.smart_night_light,
                ATTR_AUTOMATIC_COLOR_TEMPERATURE: state.automatic_color_temperature,
            }
        )


class XiaomiPhilipsEyecareLamp(XiaomiPhilipsGenericLight):
    """Representation of a Xiaomi Philips Eyecare Lamp 2."""

    def __init__(self, name, light, model, unique_id, device_info=None):
        """Initialize the light device."""
        super().__init__(name, light, model, unique_id, device_info=device_info)

        self._state_attrs.update(
            {ATTR_REMINDER: None, ATTR_NIGHT_LIGHT_MODE: None, ATTR_EYECARE_MODE: None}
        )

    async def async_update(self):
        """Fetch state from the device."""
        try:
            state = await self.hass.async_add_executor_job(self._light.status)
        except DeviceException as ex:
            if self._available:
                self._available = False
                _LOGGER.error("Got exception while fetching the state: %s", ex)

            return

        _LOGGER.debug("Got new state: %s", state)
        self._available = True
        self._state = state.is_on
        self._brightness = ceil((255 / 100.0) * state.brightness)

        delayed_turn_off = self.delayed_turn_off_timestamp(
            state.delay_off_countdown,
            dt.utcnow(),
            self._state_attrs[ATTR_DELAYED_TURN_OFF],
        )

        self._state_attrs.update(
            {
                ATTR_SCENE: state.scene,
                ATTR_DELAYED_TURN_OFF: delayed_turn_off,
                ATTR_REMINDER: state.reminder,
                ATTR_NIGHT_LIGHT_MODE: state.smart_night_light,
                ATTR_EYECARE_MODE: state.eyecare,
            }
        )

    async def async_set_delayed_turn_off(self, time_period: timedelta):
        """Set delayed turn off."""
        await self._try_command(
            "Setting the turn off delay failed.",
            self._light.delay_off,
            round(time_period.total_seconds() / 60),
        )

    async def async_reminder_on(self):
        """Enable the eye fatigue notification."""
        await self._try_command(
            "Turning on the reminder failed.", self._light.reminder_on
        )

    async def async_reminder_off(self):
        """Disable the eye fatigue notification."""
        await self._try_command(
            "Turning off the reminder failed.", self._light.reminder_off
        )

    async def async_night_light_mode_on(self):
        """Turn the smart night light mode on."""
        await self._try_command(
            "Turning on the smart night light mode failed.",
            self._light.smart_night_light_on,
        )

    async def async_night_light_mode_off(self):
        """Turn the smart night light mode off."""
        await self._try_command(
            "Turning off the smart night light mode failed.",
            self._light.smart_night_light_off,
        )

    async def async_eyecare_mode_on(self):
        """Turn the eyecare mode on."""
        await self._try_command(
            "Turning on the eyecare mode failed.", self._light.eyecare_on
        )

    async def async_eyecare_mode_off(self):
        """Turn the eyecare mode off."""
        await self._try_command(
            "Turning off the eyecare mode failed.", self._light.eyecare_off
        )

    @staticmethod
    def delayed_turn_off_timestamp(
        countdown: int, current: datetime, previous: datetime
    ):
        """Update the turn off timestamp only if necessary."""
        if countdown is not None and countdown > 0:
            new = current.replace(second=0, microsecond=0) + timedelta(
                minutes=countdown
            )

            if previous is None:
                return new

            lower = timedelta(minutes=-DELAYED_TURN_OFF_MAX_DEVIATION_MINUTES)
            upper = timedelta(minutes=DELAYED_TURN_OFF_MAX_DEVIATION_MINUTES)
            diff = previous - new
            if lower < diff < upper:
                return previous

            return new

        return None


class XiaomiPhilipsEyecareLampAmbientLight(XiaomiPhilipsAbstractLight):
    """Representation of a Xiaomi Philips Eyecare Lamp Ambient Light."""

    def __init__(self, name, light, model, unique_id, device_info=None):
        """Initialize the light device."""
        name = f"{name} Ambient Light"
        if unique_id is not None:
            unique_id = f"{unique_id}-ambient"
        super().__init__(name, light, model, unique_id, device_info=device_info)
        if device_info is not None:
            self._name = "Ambient light"

    async def async_turn_on(self, **kwargs):
        """Turn the light on."""
        if ATTR_BRIGHTNESS in kwargs:
            brightness = kwargs[ATTR_BRIGHTNESS]
            percent_brightness = ceil(100 * brightness / 255.0)

            _LOGGER.debug(
                "Setting brightness of the ambient light: %s %s%%",
                brightness,
                percent_brightness,
            )

            result = await self._try_command(
                "Setting brightness of the ambient failed: %s",
                self._light.set_ambient_brightness,
                percent_brightness,
            )

            if result:
                self._brightness = brightness
        else:
            await self._try_command(
                "Turning the ambient light on failed.", self._light.ambient_on
            )

    async def async_turn_off(self, **kwargs):
        """Turn the light off."""
        await self._try_command(
            "Turning the ambient light off failed.", self._light.ambient_off
        )

    async def async_update(self):
        """Fetch state from the device."""
        try:
            state = await self.hass.async_add_executor_job(self._light.status)
        except DeviceException as ex:
            if self._available:
                self._available = False
                _LOGGER.error("Got exception while fetching the state: %s", ex)

            return

        _LOGGER.debug("Got new state: %s", state)
        self._available = True
        self._state = state.ambient
        self._brightness = ceil((255 / 100.0) * state.ambient_brightness)


class XiaomiPhilipsMoonlightLamp(XiaomiPhilipsBulb):
    """Representation of a Xiaomi Philips Zhirui Bedside Lamp."""

    _attr_supported_color_modes = {ColorMode.COLOR_TEMP, ColorMode.HS}

    def __init__(
        self, name, light, model, unique_id, auto_midnight_mode, device_info=None
    ):
        """Initialize the light device."""
        super().__init__(name, light, model, unique_id, device_info=device_info)

        self._music_mode = False
        self._hs_color = None
        self._auto_midnight_mode = auto_midnight_mode
        self._state_attrs.pop(ATTR_DELAYED_TURN_OFF)
        self._state_attrs.update(
            {
                ATTR_SLEEP_ASSISTANT: None,
                ATTR_SLEEP_OFF_TIME: None,
                ATTR_TOTAL_ASSISTANT_SLEEP_TIME: None,
                ATTR_BRAND_SLEEP: None,
                ATTR_BRAND: None,
            }
        )

    @property
    def min_color_temp_kelvin(self):
        """Return the warmest color_temp that this light supports."""
        return 1700

    @property
    def max_color_temp_kelvin(self):
        """Return the coldest color_temp that this light supports."""
        return 6600

    @property
    def hs_color(self) -> tuple:
        """Return the hs color value."""
        return self._hs_color

    @property
    def color_mode(self):
        """Return the color mode of the light."""
        if self.hs_color:
            return ColorMode.HS
        return ColorMode.COLOR_TEMP

    async def async_turn_on(self, **kwargs):
        """Turn the light on."""
        if ATTR_COLOR_TEMP_KELVIN in kwargs:
            color_temp = kwargs[ATTR_COLOR_TEMP_KELVIN]
            percent_color_temp = self.translate(
                color_temp,
                self.min_color_temp_kelvin,
                self.max_color_temp_kelvin,
                CCT_MIN,
                CCT_MAX,
            )

        if ATTR_BRIGHTNESS in kwargs:
            brightness = kwargs[ATTR_BRIGHTNESS]
            percent_brightness = ceil(100 * brightness / 255.0)

        if ATTR_HS_COLOR in kwargs:
            hs_color = kwargs[ATTR_HS_COLOR]
            rgb = color.color_hs_to_RGB(*hs_color)

        if ATTR_BRIGHTNESS in kwargs and ATTR_HS_COLOR in kwargs:
            _LOGGER.debug(
                "Setting brightness and color: %s %s%%, %s",
                brightness,
                percent_brightness,
                rgb,
            )

            result = await self._try_command(
                "Setting brightness and color failed: %s bri, %s color",
                self._light.set_brightness_and_rgb,
                percent_brightness,
                rgb,
            )

            if result:
                self._hs_color = hs_color
                self._brightness = brightness

        elif ATTR_BRIGHTNESS in kwargs and ATTR_COLOR_TEMP_KELVIN in kwargs:
            _LOGGER.debug(
                "Setting brightness and color temperature: "
                "%s %s%%, %s kelvin, %s%% cct",
                brightness,
                percent_brightness,
                color_temp,
                percent_color_temp,
            )

            token = self._set_pending_color_temp(color_temp, percent_color_temp)

            result = await self._try_color_temp_command(
                token,
                "Setting brightness and color temperature failed: %s bri, %s cct",
                self._light.set_brightness_and_color_temperature,
                percent_brightness,
                percent_color_temp,
            )

            if result:
                self._brightness = brightness
            elif result is False:
                self._clear_pending_color_temp(token)
                _LOGGER.debug(
                    "Color temperature command failed. Waiting for next device state update."
                )

        elif ATTR_HS_COLOR in kwargs:
            _LOGGER.debug("Setting color: %s", rgb)

            result = await self._try_command(
                "Setting color failed: %s", self._light.set_rgb, rgb
            )

            if result:
                self._hs_color = hs_color

        elif ATTR_COLOR_TEMP_KELVIN in kwargs:
            _LOGGER.debug(
                "Setting color temperature: %s kelvin, %s%% cct",
                color_temp,
                percent_color_temp,
            )

            token = self._set_pending_color_temp(color_temp, percent_color_temp)

            result = await self._try_color_temp_command(
                token,
                "Setting color temperature failed: %s cct",
                self._light.set_color_temperature,
                percent_color_temp,
            )

            if result is False:
                self._clear_pending_color_temp(token)
                _LOGGER.debug(
                    "Color temperature command failed. Waiting for next device state update."
                )

        elif ATTR_BRIGHTNESS in kwargs:
            brightness = kwargs[ATTR_BRIGHTNESS]
            percent_brightness = ceil(100 * brightness / 255.0)

            if (
                self._auto_midnight_mode
                and percent_brightness >= 1
                and percent_brightness <= 3
            ):
                _LOGGER.info(
                    "Brightness set to %s%% for %s, automatically activating scene 6 (midnight mode)",
                    percent_brightness,
                    self._name,
                )

                result = await self._try_command(
                    "Setting scene 6 failed", self._light.set_scene, 6
                )

                if result:
                    self._state = True
                    self._brightness = brightness
                    return
                else:
                    _LOGGER.error(
                        "Failed to set scene 6 for %s, falling back to brightness",
                        self._name,
                    )

            _LOGGER.debug("Setting brightness: %s %s%%", brightness, percent_brightness)

            result = await self._try_command(
                "Setting brightness failed: %s",
                self._light.set_brightness,
                percent_brightness,
            )

            if result:
                self._brightness = brightness

        else:
            await self._try_command("Turning the light on failed.", self._light.on)

    async def async_update(self):
        """Fetch state from the device."""
        try:
            state = await self.hass.async_add_executor_job(self._light.status)
        except DeviceError as error:
            if error.code == -5001:
                if not self._music_mode:
                    self._music_mode = True
                    _LOGGER.info("Device in music mode. Update skipped.")
                return
            raise
        except DeviceException as ex:
            if self._available:
                self._available = False
                _LOGGER.error("Got exception while fetching the state: %s", ex)

            return

        _LOGGER.debug("Got new state: %s", state)
        self._music_mode = False
        self._available = True
        self._state = state.is_on
        self._brightness = ceil((255 / 100.0) * state.brightness)
        self._update_color_temp_from_state(state.color_temperature)

        self._hs_color = color.color_RGB_to_hs(*state.rgb)

        self._state_attrs.update(
            {
                ATTR_SCENE: state.scene,
                ATTR_SLEEP_ASSISTANT: state.sleep_assistant,
                ATTR_SLEEP_OFF_TIME: state.sleep_off_time,
                ATTR_TOTAL_ASSISTANT_SLEEP_TIME: state.total_assistant_sleep_time,
                ATTR_BRAND_SLEEP: state.brand_sleep,
                ATTR_BRAND: state.brand,
            }
        )

    async def async_set_delayed_turn_off(self, time_period: timedelta):
        """Set delayed turn off. Unsupported on Moonlight lamps."""
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="service_not_supported",
            translation_placeholders={"service": "light_set_delayed_turn_off"},
        )
