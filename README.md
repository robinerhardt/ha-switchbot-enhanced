<p align="center"><img src="custom_components/switchbot_enhanced/brand/icon.png" alt="SwitchBot" width="72"></p>

# SwitchBot Meter Pro Enhanced for Home Assistant

[![Latest release](https://img.shields.io/github/v/release/robinerhardt/ha-switchbot-enhanced)](https://github.com/robinerhardt/ha-switchbot-enhanced/releases/latest)
[![Home Assistant 2026.11+](https://img.shields.io/badge/Home%20Assistant-2026.11%2B-18BCF2?logo=homeassistant&logoColor=white)](https://www.home-assistant.io/)
[![Tests](https://github.com/robinerhardt/ha-switchbot-enhanced/actions/workflows/python-compatibility.yaml/badge.svg)](https://github.com/robinerhardt/ha-switchbot-enhanced/actions/workflows/python-compatibility.yaml)
[![Hassfest](https://github.com/robinerhardt/ha-switchbot-enhanced/actions/workflows/hassfest.yaml/badge.svg)](https://github.com/robinerhardt/ha-switchbot-enhanced/actions/workflows/hassfest.yaml)
[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)

A local Bluetooth integration for the **SwitchBot Meter Pro** and **Meter Pro CO₂**. It works with a Bluetooth adapter or a connectable Bluetooth proxy. A SwitchBot account or Hub is optional.

<!-- ha-marketplace:exclude-start -->

[![Marketplace custom repository](https://img.shields.io/badge/Marketplace-Custom%20repository-blue)](#installation)

[![Open in Home Assistant Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=robinerhardt&repository=ha-switchbot-enhanced&category=integration)
[![Set up integration](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=switchbot_enhanced)

<!-- ha-marketplace:exclude-end -->

## Highlights

- **Home Assistant weather on the meter.** Pick a weather entity to show its current condition, outdoor temperature and humidity on the Meter Pro CO₂ display. Use a weather provider or combine its condition with readings from your own outdoor sensors.
- **Indoor and outdoor readings on one display.** Choose the meter's own readings, Home Assistant weather, or a paired SwitchBot Outdoor Meter. On the CO₂ model, optionally alternate between indoor readings and weather while on USB power.
- **Clock and device controls.** Sync the clock automatically or on demand, set a time zone per meter, choose the top-button function, and adjust measurement intervals, comfort limits, alarms and calibration.
- **CO₂ extras.** Read CO₂, set the USB measurement interval and air-quality thresholds, and preview or import verified batches of device history.

## Compatibility

| Feature | Official SwitchBot Bluetooth | Enhanced Meter Pro | Enhanced Meter Pro CO₂ |
| --- | :---: | :---: | :---: |
| Temperature, humidity and battery readings | ✓ | ✓ | ✓ |
| CO₂ readings | ✓ on Meter Pro CO₂ | — | ✓ |
| Manual clock synchronization | ✓ | ✓ | ✓ |
| Automatic clock sync and per-meter time zone | — | ✓ | ✓ |
| Select the lower display source and pair an Outdoor Meter | — | ✓ | ✓ |
| Home Assistant weather on the display | — | — | ✓ |
| CO₂ alarm, air-quality thresholds and USB interval controls | — | — | ✓ |
| Device history preview and verified batch import | — | — | ✓ |
| Other SwitchBot devices, such as locks and curtains | ✓ | — | — |

The official column refers to the built-in Bluetooth integration in Home Assistant 2026.12.0. [Official device list](https://www.home-assistant.io/integrations/switchbot/#other-supported-devices) · [Home Assistant 2026.12.0 source](https://github.com/home-assistant/core/tree/2026.12.0/homeassistant/components/switchbot)

Requires **Home Assistant 2026.11 or newer**. Firmware can affect which settings the meter reports or applies. Automated tests run on Home Assistant 2026.12.0. Some BLE features still need confirmation across hardware and firmware versions, particularly on the regular Meter Pro.

The enhanced integration sets up only these two models. You can keep the [official SwitchBot integration](https://www.home-assistant.io/integrations/switchbot/) for other devices and existing automations.

<!-- ha-marketplace:exclude-start -->

## Installation

1. Open the **Marketplace** button above, or add `robinerhardt/ha-switchbot-enhanced` under **Settings → Marketplace → Custom repositories** as an **Integration**.
2. Install **SwitchBot Meter Pro (Enhanced)** and restart Home Assistant if prompted.
3. Go to **Settings → Devices & services** and add your discovered meter through **SwitchBot Meter Pro (Enhanced)**.

<details>
<summary>Manual installation or switching from another fork</summary>

For manual installation, copy the complete [custom_components/switchbot_enhanced](custom_components/switchbot_enhanced/) directory, including its private library, into your Home Assistant configuration directory under `custom_components/`. Restart Home Assistant and add the integration.

If switching from a fork that already uses the `switchbot_enhanced` domain, back up Home Assistant and remove that fork's installation before installing this one. Check your entities after restarting, since existing entity IDs may differ.

</details>

<!-- ha-marketplace:exclude-end -->

## Configuration

The **Configure** dialog opens after setup and can be reopened under **Settings → Devices & services**. Use the meter's device page to find its readings and controls. Optional entities can be enabled there.

### Display local weather

On the **Meter Pro CO₂**:

1. Under **Configure**, select a **Weather entity** to start sending weather.
2. On the device page, set **Display source (slot 2)** to **Local weather** to show outdoor temperature and humidity on the lower display.

The separate weather symbol can update even when the lower display shows indoor readings. Clear the weather entity to stop sending weather.

**Using your own sensors?** Temperature and humidity sensors are separate `sensor.*` entities. To use them for the display, create a **Template Weather** entity. Use your outdoor sensors for temperature and humidity, and a weather provider for the condition icon. Then select that weather entity in the integration. [Template Weather documentation](https://www.home-assistant.io/integrations/template/#weather)

<details>
<summary>Weather timing, automatic display switching and manual control</summary>

- Weather uploads default to **15 minutes on USB** and **60 minutes on batteries** or when power status is unknown. A clear night uses no weather icon. Missing measurements are skipped.
- On USB, set **Alternate indoor readings and weather** to switch the lower display between the meter and weather. Enter `0` to turn it off. A switch to weather checks Home Assistant for fresh values and uploads changes before showing them.
- Automatic IN/OUT marks the meter's own readings **IN** and weather or a paired outdoor sensor **OUT**. The mark is independent of the source.
- Stale weather is hidden after **180 minutes** by default, provided Home Assistant is running and the meter is reachable. Enable **Show weather again after stale data clears** to restore the display automatically when fresh data returns.
- To send values manually or from an automation, clear the weather entity and use **Meter Pro: Set Weather**. The action accepts an icon, temperature in °C and relative humidity in percent. Omitted values remain stored on the meter. Choose **Device sensor** to return the lower display to the meter's measurements.

</details>

### Device clock

Enable **Automatically synchronize device clock** to correct drift or a changed time zone. Clock checks default to 60 minutes. Leave **Device clock time zone** blank to follow Home Assistant, or enter an identifier such as `Europe/Berlin`. The time zone applies to automatic sync and the **Sync date and time** button. [Time zone list](https://en.wikipedia.org/wiki/List_of_tz_database_time_zones)

## Advanced features

<details>
<summary>Pair an Outdoor Meter or ESPHome beacon</summary>

In **Developer Tools → Actions**, open **Meter Pro: Set External Sensor MAC** (`switchbot_enhanced.meter_pro_set_external_sensor_mac`). Select your display meter, enter the outdoor sensor's Bluetooth MAC address and choose **slot 2** for the lower display. Then select **Outdoor Meter** as the display source. The outdoor sensor broadcasts its readings directly to the display meter while in Bluetooth range.

An ESPHome beacon can also broadcast compatible data. Pair the beacon's Bluetooth address in the same way. To clear a pairing, use `00:00:00:00:00:00` and select the display source you want afterwards. [ESPHome example](examples/esphome_switchbot_outdoor_meter.yaml)

</details>

<details>
<summary>Device history preview and Recorder import</summary>

On the CO₂ model, use `switchbot_enhanced.meter_pro_read_history` in **Developer Tools → Actions**. The default preview contains 16 records. Use `offset` and `limit` to choose a batch of up to 64 records.

Compare the timestamps, order and measurements with the SwitchBot app for the same period. Then run `switchbot_enhanced.meter_pro_import_history` with the same device, offset, limit and the preview's token. It queues complete past hours as separate external Recorder statistics for temperature, humidity and CO₂. A repeated import updates the same hourly rows. Physical verification of the device's history timestamps and page order is still pending.

</details>

<details>
<summary>Entity and action reference</summary>

| | Both models | Meter Pro CO₂ extras |
| --- | --- | --- |
| Readings | Temperature, humidity, battery, firmware, Bluetooth signal, alarm status | CO₂, USB-C power, CO₂ reporting threshold |
| Settings | Display source, date and time formats, temperature and humidity interval, clock, top-button function, IN/OUT, battery icon, comfort limits and calibration offsets | USB and battery CO₂ intervals, air-quality thresholds, buzzer volume, weather |
| Buttons | Sync date and time, refresh temperature and humidity | Refresh CO₂, stop active alarm, play alarm sound, calibrate CO₂ |

Use **Developer Tools → Actions** for temperature, humidity and CO₂ alarm limits, direct weather updates, display sources and outdoor sensor pairing. These actions target the enhanced device entry. For **Play alarm sound**, the integration briefly toggles sound and verifies restoration of the previous mode and volume. The confirmation tone depends on firmware. [SwitchBot Bluetooth protocol](https://github.com/OpenWonderLabs/SwitchBotAPI-BLE/blob/latest/devicetypes/meter.md)

</details>

## Troubleshooting

| Problem | What to check |
| --- | --- |
| Device is missing during setup | Check Bluetooth range and active connections on the proxy. |
| Weather icon appears with no outdoor readings | Choose **Local weather** under **Display source (slot 2)**. |
| Settings briefly show **Unknown** | Give the meter time for the first Bluetooth read. Buttons have no state until first pressed. |
| Options show internal field names after an update | Reload the Home Assistant app or browser. |
| Duplicate entities or failed connections | Check whether the same meter is configured in both integrations. |

When opening an issue, include the integration version, model, firmware, Bluetooth connection type and relevant redacted logs. [GitHub Issues](https://github.com/robinerhardt/ha-switchbot-enhanced/issues)

## Acknowledgments

This project builds on the work of:

- [Mathis Müller](https://github.com/mathismueller/ha-switchbot), author of the original enhanced integration.
- [RReverser](https://github.com/RReverser/ha-switchbot), whose fork and [modified PySwitchbot library](https://github.com/RReverser/pySwitchbot) provide direct weather and display-source functionality.
- [Home Assistant Core](https://github.com/home-assistant/core), particularly the original SwitchBot integration authors and maintainers: Daniel Hjelseth Høyer, RenierM26, murtas, Eloston, dsypniewski, zerzhang and other contributors.
- [PySwitchbot](https://github.com/sblibs/pySwitchbot), originally authored by Daniel Hjelseth Høyer. Special thanks to [meuxx](https://github.com/sblibs/pySwitchbot/issues/581) and [ahrmn](https://github.com/sblibs/pySwitchbot/pull/559) for community protocol research and contributions.

This independent fork focuses on dependency isolation, compatibility and documentation. Parts of the upstream project and this fork were developed with coding-agent assistance. It is not affiliated with or supported by SwitchBot, Inc. or the Home Assistant project.

## License

The integration is licensed under the [Apache License 2.0](LICENSE). The bundled PySwitchbot library retains its original [MIT license](custom_components/switchbot_enhanced/_vendor/LICENSE). See [attribution and modification notices](custom_components/switchbot_enhanced/NOTICE), [fork maintenance](docs/FORK.md) and [vendored dependency details](custom_components/switchbot_enhanced/_vendor/README.md) for the pinned source revision. The integration directory includes a copy of the Apache license so it accompanies manual and marketplace installations. SwitchBot artwork is not claimed as original project artwork.
