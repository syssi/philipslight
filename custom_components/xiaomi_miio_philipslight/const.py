"""Constants for the Xiaomi Philips Light integration."""

DOMAIN = "xiaomi_miio_philipslight"

DATA_KEY = f"light.{DOMAIN}"

SERVICES = (
    "light_set_scene",
    "light_set_delayed_turn_off",
    "light_reminder_on",
    "light_reminder_off",
    "light_night_light_mode_on",
    "light_night_light_mode_off",
    "light_eyecare_mode_on",
    "light_eyecare_mode_off",
)

CONF_MODEL = "model"
CONF_AUTO_MIDNIGHT_MODE = "auto_midnight_mode"
CONF_MAC = "mac"
CONF_FIRMWARE = "firmware"

SUPPORTED_MODELS = [
    "philips.light.sread1",
    "philips.light.sread2",
    "philips.light.ceiling",
    "philips.light.zyceiling",
    "philips.light.moonlight",
    "philips.light.bulb",
    "philips.light.candle",
    "philips.light.candle2",
    "philips.light.mono1",
    "philips.light.downlight",
    "philips.light.hbulb",
]
