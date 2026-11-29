# Xiaomi Philips Lights

![GitHub actions](https://github.com/Locodice67/philipslight/actions/workflows/ci.yaml/badge.svg)
![GitHub stars](https://img.shields.io/github/stars/Locodice67/philipslight)
![GitHub forks](https://img.shields.io/github/forks/Locodice67/philipslight)

Control Xiaomi Philips LED lamps, ceiling lamps and EyeCare lamps from Home Assistant.

This fork adds full config-entry support: UI setup, devices, entities, options and reconfigure. The upstream repository is [syssi/philipslight](https://github.com/syssi/philipslight).

Thanks to [Rytilahti](https://github.com/rytilahti/python-miio) for the original work.

## Supported devices

| Name | Model |
| --- | --- |
| Philips Smart LED Ball | `philips.light.bulb` |
| Philips Smart LED Bulb (Dimmable) | `philips.light.hbulb` |
| Philips Smart LED Ceiling Lamp | `philips.light.ceiling` |
| Philips LED Ceiling Light 620mm | `philips.light.zyceiling` |
| Philips EyeCare Smart Lamp | `philips.light.sread1` |
| Philips EyeCare Smart Lamp Gen2 | `philips.light.sread2` |
| Philips Moonlight Bedside Lamp | `philips.light.moonlight` |
| Philips Zhirui Smart LED Bulb E14 Candle (scrub) | `philips.light.candle` |
| Philips Zhirui Smart LED Bulb E14 Candle (crystal) | `philips.light.candle2` |
| Philips Zhirui Desk Lamp | `philips.light.mono1` |
| Philips Zhirui Downlight | `philips.light.downlight` |

The model can be detected automatically from the device during setup.

## Features

- Power on/off, brightness.
- Color temperature (model dependent, 1700K-6600K on Moonlight).
- Color (Moonlight and bulb models).
- Scenes (model dependent).
- Delayed turn off (model dependent).
- Night light mode, eyecare mode and reminder (EyeCare models).
- Attributes: model, scene, delayed turn off, night light mode, reminder, eyecare mode, sleep assistant (Moonlight).

## Install

### HACS

1. Open HACS, then **Integrations**.
2. Open the menu, choose **Custom repositories**.
3. Add `https://github.com/Locodice67/philipslight` with category **Integration**.
4. Install **Xiaomi Philips Lights** and restart Home Assistant.

### Manual

Copy `custom_components/xiaomi_miio_philipslight` into your Home Assistant `config/custom_components` directory and restart Home Assistant.

## Setup

The integration is configured from the UI:

1. Go to **Settings > Devices & services**.
2. Select **Add integration** and choose **Lampes Xiaomi Philips** / **Xiaomi Philips Lights**.
3. Enter:
   - **Host**: IP address of the lamp.
   - **Token**: 32-character API token. See the [Xiaomi cloud token extractor](https://www.home-assistant.io/integrations/xiaomi_miio/#xiaomi-cloud-tokens-extractor).
   - **Name**: optional, defaults to the detected model.
   - **Model**: keep **Auto-detect** unless detection fails.
   - **Automatic Midnight mode**: Moonlight only, switches to scene 6 at 1-3% brightness.
4. Submit. A device and its entities are created.

### Options and reconfigure

- **Configure** on the entry opens the options: automatic Midnight mode.
- **Reconfigure** updates host, token, name or automatic Midnight mode without deleting the entry.

### Migrating from YAML

Remove any `light: - platform: xiaomi_miio_philipslight` block **before** adding the UI entry. Keeping both creates a `unique_id` collision and the config-entry entity is rejected.

## Debugging

```yaml
logger:
  default: warning
  logs:
    custom_components.xiaomi_miio_philipslight: debug
    miio: debug
```

## Services

All services accept `entity_id`, `device_id`, `area_id` or `label_id` as target. Without a target, all configured lamps are used.

| Service | Description |
| --- | --- |
| `xiaomi_miio_philipslight.light_set_scene` | Set a scene, 1 to 6. Model dependent. |
| `xiaomi_miio_philipslight.light_set_delayed_turn_off` | Turn off after a delay. Not supported by Moonlight. |
| `xiaomi_miio_philipslight.light_reminder_on` | Enable the eye fatigue reminder. EyeCare only. |
| `xiaomi_miio_philipslight.light_reminder_off` | Disable the eye fatigue reminder. EyeCare only. |
| `xiaomi_miio_philipslight.light_night_light_mode_on` | Enable night light mode. EyeCare only. |
| `xiaomi_miio_philipslight.light_night_light_mode_off` | Disable night light mode. EyeCare only. |
| `xiaomi_miio_philipslight.light_eyecare_mode_on` | Enable eyecare mode. EyeCare only. |
| `xiaomi_miio_philipslight.light_eyecare_mode_off` | Disable eyecare mode. EyeCare only. |

Unsupported combinations raise a Home Assistant error instead of silently doing nothing.

Example:

```yaml
action: xiaomi_miio_philipslight.light_set_scene
target:
  area_id: chambre_parentale
data:
  scene: 2
```

## Notes

- Version and changelog: [releases](https://github.com/Locodice67/philipslight/releases).
- Polling interval: 2 minutes (miio devices are slow to answer).
- The upstream PR for the config-entry work is [syssi/philipslight#83](https://github.com/syssi/philipslight/pull/83).
