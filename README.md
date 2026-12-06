<p align="center"><img src="custom_components/switchbot_enhanced/brand/icon.png" alt="SwitchBot" width="72"></p>

# SwitchBot Meter Pro Enhanced for Home Assistant

[![Latest release](https://img.shields.io/github/v/release/robinerhardt/ha-switchbot-enhanced)](https://github.com/robinerhardt/ha-switchbot-enhanced/releases/latest)
[![Home Assistant](https://img.shields.io/badge/Home%20Assistant-2026.11%2B-18BCF2?logo=homeassistant&logoColor=white)](https://www.home-assistant.io/)
[![Marketplace](https://img.shields.io/badge/Marketplace-Custom%20integration-blue)](https://github.com/robinerhardt/ha-switchbot-enhanced)
[![Python compatibility](https://github.com/robinerhardt/ha-switchbot-enhanced/actions/workflows/python-compatibility.yaml/badge.svg)](https://github.com/robinerhardt/ha-switchbot-enhanced/actions/workflows/python-compatibility.yaml)
[![Hassfest](https://github.com/robinerhardt/ha-switchbot-enhanced/actions/workflows/hassfest.yaml/badge.svg)](https://github.com/robinerhardt/ha-switchbot-enhanced/actions/workflows/hassfest.yaml)
[![License](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE)

Bring local weather to your SwitchBot Meter Pro CO₂ display and unlock additional device controls in Home Assistant. Communicate locally over Bluetooth, without requiring the SwitchBot cloud or a SwitchBot Hub.

> **About this fork:** This is an independent fork of [RReverser/ha-switchbot](https://github.com/RReverser/ha-switchbot), originally developed by [Mathis Müller](https://github.com/mathismueller/ha-switchbot). It retains their Meter Pro enhancements and isolates the modified Bluetooth library so it can coexist with the official Home Assistant SwitchBot integration.

<!-- ha-marketplace:exclude-start -->

[![Open in Home Assistant Marketplace](https://my.home-assistant.io/badges/marketplace_repository.svg)](https://my.home-assistant.io/redirect/marketplace_repository/?owner=robinerhardt&repository=ha-switchbot-enhanced&category=integration)
[![Set up integration](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=switchbot_enhanced)

<!-- ha-marketplace:exclude-end -->

[Installation](#installation) · [Configuration](#configuration) · [Local weather](#display-local-weather) · [History preview](#device-history-preview) · [Troubleshooting](#troubleshooting)

## Highlights

- Push weather conditions, outdoor temperature and humidity directly to the Meter Pro CO₂ over Bluetooth.
- Choose which data source is displayed on each LCD profile.
- Control measurement intervals, comfort thresholds, clock settings and more.
- Use a local Bluetooth adapter or an existing connectable ESPHome Bluetooth proxy.
- Keep the official SwitchBot integration for locks, curtains and other devices.
- No custom device firmware or additional ESP32 weather beacon is required for direct weather updates on the CO₂ model.

On the CO₂ model, you can enable the **USB CO₂ measurement interval** and **CO₂ reporting threshold** diagnostic sensors to read the current settings in seconds and ppm.

On the device page, enter a whole number of seconds under **CO₂ measurement interval (USB)**. The separate battery selector addresses the battery profile. **Top button function** controls the extra action performed when the top button refreshes the readings. **Show OUT icon on display** changes the IN/OUT label on both slots. Use **Display source (slot 2)** to choose the actual readings.

Use **Set USB-powered CO2 measurement interval** to change the USB setting in seconds. The action reads the value back before reporting success. On either model, **Configure temperature or humidity alarm** updates one channel while preserving the other. Choose Celsius (−20 to 80 in tenths) or relative humidity (0 to 99 in whole percent), then select an inside-range, outside-range or off mode. [SwitchBot BLE settings](https://github.com/OpenWonderLabs/SwitchBotAPI-BLE/blob/latest/devicetypes/meter.md#meter-pro-and-meter-pro-co2-settings)

Both models read the date format and battery-icon setting from the display profile when the firmware reports them. Missing or unrecognized settings appear as unknown.

Both models read the four comfort limits from the meter. Changing one limit keeps the other three values, including limits set in the SwitchBot app.

The optional **Active device alarm** diagnostic sensor shows the last polled alarm status on either model. For Meter Pro CO₂, the **Configure Meter Pro CO2 alarm** action accepts both limits (400–2000 ppm in 100 ppm steps) and an inside-range, outside-range or off mode.

On the Meter Pro CO₂, use the **Play alarm sound** button in a dashboard or call it from an automation with **Button: Press**. It briefly toggles the alarm sound setting to trigger the device's confirmation tone, then restores and verifies the previous alarm mode and volume. It skips playback if a device alarm is already active. The tone depends on firmware behavior. If Bluetooth disconnects during restoration, check the alarm settings on the meter.

## Compatibility

| | Meter Pro | Meter Pro CO₂ |
| --- | :---: | :---: |
| Temperature, humidity and battery readings | Yes | Yes |
| CO₂ readings and dedicated CO₂ controls | No | Yes |
| Weather condition selector | Not exposed | Exposed |
| Direct weather temperature and humidity | Not exposed | Available in vendored library |
| Display-source action and slot 2 selector | Available in integration | Available in integration |
| External Outdoor Meter pairing / ESPHome beacon | Supported by inherited implementation | Supported by inherited implementation |

Requires **Home Assistant 2026.11 or newer**. Automated library isolation and platform import checks have passed on Home Assistant 2026.12.0. The fork uses reverse-engineered BLE commands; hardware and firmware compatibility are not guaranteed. Physical-device testing of this fork remains pending, particularly on the non-CO₂ model.

<!-- ha-marketplace:exclude-start -->

## Installation

**Do I need the official SwitchBot integration?** No. Automatic discovery and manual setup accept only Meter Pro and Meter Pro CO₂. Enhanced connects to these two models independently. You need a Bluetooth adapter or a connectable Bluetooth proxy accessible to Home Assistant. Keep the [official SwitchBot Bluetooth integration](https://www.home-assistant.io/integrations/switchbot/) configured for any other devices or existing automations that use its entities.

### Home Assistant Marketplace (recommended)

1. Open **Settings → Marketplace** in Home Assistant.
2. Open the menu and choose **Custom repositories**.
3. Add `https://github.com/robinerhardt/ha-switchbot-enhanced` as an **Integration**, or use the Marketplace button above.
4. Install SwitchBot Meter Pro (Enhanced) and restart Home Assistant if requested.
5. Under **Settings → Devices & services**, add the enhanced integration or use the setup button above.

If switching from a different fork, first back up Home Assistant. Remove the old custom repository and its installed integration files before installing this fork, so two repositories do not manage the same domain. Keep existing enhanced configuration entries if possible, and verify them after restarting; migration of entity IDs is not guaranteed.

### Manual installation

Copy the complete [custom_components/switchbot_enhanced](custom_components/switchbot_enhanced/) directory, including its private library, into your Home Assistant configuration directory under `custom_components/`. Restart Home Assistant and add the integration.

<!-- ha-marketplace:exclude-end -->

## Configuration

1. Ensure the Meter Pro is within range of a Bluetooth adapter or an ESPHome proxy with active connections enabled.
2. Add the discovered device through **SwitchBot Meter Pro (Enhanced)**.
3. Open its device page to find the available entities. Some advanced entities are disabled by default; enable them only if needed.
4. Keep other SwitchBot products in the official integration. If the same Meter Pro is configured twice and experiences connection problems, disable its duplicate entry in the official integration, not the integration for your other devices.

## Display local weather

Automatic weather synchronization is optional and disabled by default. It is offered only for Meter Pro CO₂ because the vendored library implements its weather read/write methods on that model. The regular Meter Pro does not receive weather entities or weather service calls.

After adding a Meter Pro, Home Assistant opens the integration’s **Configure** dialog. You can change all settings there later. On the Meter Pro CO₂, select a weather entity in this dialog to start weather uploads. Clear the entity to stop uploads. Choose **Local weather** under **Display source (slot 2)** if you also want the outdoor readings on the lower display. The first upload starts when the integration starts and Bluetooth is reachable. Weather uploads default to every 60 minutes on batteries or with unknown power status, and every 15 minutes on USB. Weather is considered stale after 180 minutes. Temperature is converted to °C. Humidity outside 1–99% and missing values are skipped.

The **Display source (slot 2)** select reads the source from the device settings response and lets you switch among the internal sensor, local weather, Outdoor Meter, and none. Local weather is available only on the CO₂ model. Fog and cloudy wind use the cloud icon, hail uses rain, and clear nights hide the sun icon. Conditions without a suitable symbol preserve the current icon. The pre-existing IN/OUT switch remains a separate icon control. This read path is implemented in the vendored library; physical-device behavior has not been validated for this release.

Automatic weather updates also send weather when the lower display is using another source. This can still update the separate weather symbol. Clear the weather entity if you use neither the symbol nor weather values. Meter readings and clock sync continue independently.

With a weather entity selected, the manual **Weather condition** control is hidden. The optional weather temperature and humidity fields can still show the meter's stored values. Manual writes through those controls or the **Set Weather** action require clearing the weather entity in **Configure**.

The default **Set the lower display IN/OUT icon automatically** uses IN for the meter's own readings and OUT for Home Assistant weather or a paired Outdoor Meter when selecting the lower display source. To rotate the lower display between the meter and weather, set **Alternate indoor readings and weather** to an interval from 1 to 1440 minutes. The default of 0 keeps rotation off. Rotation requires USB power and leaves other display sources alone. Before switching to weather, the integration checks the latest fresh data in Home Assistant and uploads it only if it differs from the last confirmed values. At the regular upload interval, it checks the actual device values and skips the write when they already match.

When weather is stale, the integration hides display slots that currently use local weather only while Home Assistant is running and Bluetooth can connect to the device. It changes those slots to `none`; stored weather values remain on the device. Restoring the previous source when fresh weather returns is a separate opt-in setting. Without that setting, change the slot back manually using the display-source action. Home Assistant shutdown or loss of Bluetooth does not trigger stale cleanup.

On the Meter Pro CO₂, weather data and the display source are separate settings. First select a display slot that uses local weather, then send values manually if automatic sync is disabled.

To switch the lower display back, select **Device sensor**. To stop weather uploads as well, clear the weather entity. For an Outdoor Meter, pair it with the slot first.

### Device clock

For either meter, configure **Automatically synchronize device clock** in the integration entry’s **Configure** dialog. The clock has its own interval (5–1440 minutes, default 60) and works without a weather entity. Clock checks are enabled by default when no clock preference has been saved, including after an upgrade. An explicitly disabled clock stays off. Leave **Device clock time zone** blank to follow Home Assistant. To set a different time zone for this meter, enter an IANA identifier such as `Europe/Berlin`. See the [full time zone list](https://en.wikipedia.org/wiki/List_of_tz_database_time_zones). Saving a different time zone immediately attempts a one-time Bluetooth sync even if periodic sync is off. The selection applies to both manual and automatic clock sync. The first check runs after one interval; the sync button remains available for an immediate update.


## Device history preview

For the Meter Pro CO₂, run `switchbot_enhanced.meter_pro_read_history` in **Developer Tools → Actions** with the enhanced device ID. The default preview returns 16 records starting at index 0. Use `offset` and `limit` (up to 64) to select a batch. The device supplies a range and sampling interval, from which the integration calculates Unix timestamps. Physical verification of page order and timing is pending.

<details>
<summary>Manually import a verified batch into Recorder</summary>

1. Compare the preview’s timestamps, order and measurements with the SwitchBot app for the same period. If they differ, stop at the preview.
2. Run `switchbot_enhanced.meter_pro_import_history` with the same device, offset and limit. Paste the returned `preview_token`. If the readings have changed, the action asks for a new preview.
3. The action queues minimum, mean and maximum values for temperature, humidity and CO₂ in three separate external statistics. Its response lists their IDs and the number of complete UTC hours queued. Existing sensor history stays separate. Repeating an import updates the same hourly rows.

Only finished hours containing every expected sample are eligible. Use overlapping batches at hour boundaries. If one hour contains more than 64 samples, this bounded import cannot cover it. Recorder must be enabled. Imports run only when you invoke the action.

</details>

<details>
<summary>Manual weather actions, YAML automation and display reset</summary>

### 1. Configure the display

Use **Developer tools → Actions** and select **Meter Pro: Set Display Source**. Replace the example device ID with the enhanced device's ID, or select the device in the visual action editor.

```yaml
action: switchbot_enhanced.meter_pro_set_display_source
data:
  device_id: YOUR_DEVICE_ID
  slot: 2
  source: local_weather
  outdoor_icon: true
```

Slot 2 is the default visible profile on the CO₂ model according to the inherited implementation. You can leave slot 1 set to the internal sensor, allowing a return to indoor measurements via the physical button if data-source switching is enabled.

### 2. Send test weather values

```yaml
action: switchbot_enhanced.meter_pro_set_weather
data:
  device_id: YOUR_DEVICE_ID
  icon: partly_cloudy
  temperature: 8.5
  humidity: 72
```

Temperature is in °C and humidity in percent. Supported weather icons: `sunny`, `partly_cloudy`, `cloudy`, `rainy`, `pouring`, `heavy_rain`, `snowy`, `light_snow`, `heavy_snow`, `none`. Omitted values retain their previous setting.

### 3. Optional YAML automation

The built-in options above are recommended for automatic updates. A YAML automation remains available if you prefer to manage updates yourself; do not enable both methods for the same device.

This example sends current conditions once per hour and after Home Assistant starts. Replace `weather.home` and `YOUR_DEVICE_ID`. It expects a weather entity that provides temperature in °C and humidity in percent; adapt it if your provider uses other units or separate sensors. Missing or out-of-range values are skipped rather than sending invalid data.

```yaml
alias: SwitchBot Meter Pro CO2 - Local weather
triggers:
  - trigger: time_pattern
    hours: "/1"
  - trigger: homeassistant
    event: start
conditions:
  - condition: template
    value_template: >-
      {{ states('weather.home') not in ['unknown', 'unavailable']
         and state_attr('weather.home', 'temperature_unit') == '°C'
         and is_number(state_attr('weather.home', 'temperature'))
         and is_number(state_attr('weather.home', 'humidity'))
         and -127.9 <= state_attr('weather.home', 'temperature') | float <= 127.9
         and 1 <= state_attr('weather.home', 'humidity') | float <= 99 }}
actions:
  - action: switchbot_enhanced.meter_pro_set_weather
    data:
      device_id: YOUR_DEVICE_ID
      temperature: "{{ state_attr('weather.home', 'temperature') | float }}"
      humidity: "{{ state_attr('weather.home', 'humidity') | round(0) }}"
      icon: >-
        {% set icons = {
          'sunny': 'sunny', 'clear-night': 'none',
          'partlycloudy': 'partly_cloudy', 'cloudy': 'cloudy',
          'fog': 'cloudy', 'rainy': 'rainy', 'pouring': 'pouring',
          'lightning-rainy': 'pouring', 'snowy': 'snowy',
          'snowy-rainy': 'snowy', 'hail': 'rainy'
        } %}
        {{ icons.get(states('weather.home'), 'none') }}
mode: single
```

The display receives the weather values; the physical sensor continues to measure its own indoor conditions. This is a local weather feed, not a forecast fetched independently by the device. Updating too frequently may reduce battery life.

### Restore the normal display

Disable your weather automation before restoring the display or uninstalling the integration. For a Meter Pro CO₂ configured as above, send the following actions (for example as a script):

```yaml
- action: switchbot_enhanced.meter_pro_set_weather
  data:
    device_id: YOUR_DEVICE_ID
    icon: none
- action: switchbot_enhanced.meter_pro_set_display_source
  data:
    device_id: YOUR_DEVICE_ID
    slot: 2
    source: sensor
    outdoor_icon: false
```

If you changed slot 1 as well, restore it separately to its original source. Confirm the result on the device before removing the integration. Uninstalling alone does not necessarily undo persistent display settings. Stored weather values may remain internally; changing the display source hides them.

</details>

<details>
<summary>Entity and action reference, Outdoor Meter pairing and ESPHome</summary>

## Available entities

| Platform | Meter Pro and Meter Pro CO₂ | Additional CO₂ model features |
| --- | --- | --- |
| Sensors | Temperature, humidity, battery, signal strength, firmware | CO₂, USB-C power status |
| Selects | Time format, date format, temperature update interval, slot 2 display source | Buzzer volume, CO₂ update interval, weather condition |
| Numbers | Comfort temperature/humidity thresholds, calibration offsets | Display time offset, CO₂ thresholds, weather temperature/humidity |
| Switches | Battery indicator, IN/OUT indicator | Alarm buzzer |
| Buttons | Sync date/time, refresh measurements | Force CO₂ measurement, silence alarm, calibrate CO₂ |

Availability depends on the device model, firmware and enabled entities. CO₂ calibration changes sensor calibration; only use it under the manufacturer's recommended conditions.

## Actions reference

All actions use a device ID belonging to the enhanced integration.

| Action | Purpose | Important parameters |
| --- | --- | --- |
| `switchbot_enhanced.meter_pro_set_weather` | Send weather data | `icon`, `temperature` (-127.9–127.9 °C), `humidity` (1–99%) |
| `switchbot_enhanced.meter_pro_set_display_source` | Select the LCD data source | `slot` (1 or 2), `source` (`none`, `sensor`, `local_weather`, `outdoor_meter`), optional `outdoor_icon`, `mac_address` |
| `switchbot_enhanced.meter_pro_set_external_sensor_mac` | Pair an external sensor | `mac_address`, optional `slot`, `switch_display` |
| `switchbot_enhanced.meter_pro_send_raw_command` | Protocol debugging | `command` (hex); returns the raw response |

Raw commands are intended for developers who understand the protocol; arbitrary values can change device settings.

## Optional: external Outdoor Meter / ESPHome beacon

An external SwitchBot Outdoor Meter broadcasts its own readings directly to the Meter Pro when the two devices are within Bluetooth range. Home Assistant sets the pairing but does not relay those readings. You can turn off Home Assistant weather uploads if you only use the paired Outdoor Meter.

In **Developer Tools → Actions**, search for **Meter Pro: Set External Sensor MAC** (`switchbot_enhanced.meter_pro_set_external_sensor_mac`). Select your display meter as the device, enter the Outdoor Meter's Bluetooth MAC address and choose slot 2 for the lower display. The optional IN/OUT field adjusts the icons on both slots.

Use the [ESPHome example](examples/esphome_switchbot_outdoor_meter.yaml) to broadcast Home Assistant temperature and humidity entities. Then pair the BLE MAC address:

```yaml
action: switchbot_enhanced.meter_pro_set_external_sensor_mac
data:
  device_id: YOUR_DEVICE_ID
  mac_address: "AA:BB:CC:DD:EE:FF"
  slot: 1
  switch_display: true
```

Use the zero MAC address to clear that pairing, and restore the appropriate display slot to its original source. The IN/OUT indicator alone is not a reliable way to switch the data source on the CO₂ model.

</details>

## Troubleshooting

After setup, settings that require an active Bluetooth connection may show **Unknown** until the first read completes. Buttons also have no state until first pressed. After an integration update, refresh the Home Assistant app or browser if the options form shows internal field names.


| Problem | What to check |
| --- | --- |
| Setup fails with a missing PySwitchbot symbol | Ensure version 2.0.1 or later is installed, remove stale custom integration files if needed, and fully restart Home Assistant. |
| Device is not discovered | Check Bluetooth range, adapter availability and active proxy connections. |
| Weather icon appears but values do not | Set a CO₂ display slot to `local_weather`; the IN/OUT switch alone is not sufficient. |
| Values stop updating | Check the automation traces, weather attributes and Bluetooth reachability. |
| Duplicate entities or connection failures | Keep only the desired configuration entry for the same meter if necessary. |

Report reproducible issues with the Home Assistant version, integration version, device model, firmware, Bluetooth connection type and relevant redacted logs via [GitHub Issues](https://github.com/robinerhardt/ha-switchbot-enhanced/issues).

<details>
<summary>Compatibility background for version 2.0.1</summary>

Earlier versions installed a modified PySwitchbot package under the same name as the official integration's dependency. This could prevent startup with an error such as:

```text
ImportError: cannot import name 'MeterProWeatherIcon' from 'switchbot'
```

This fork bundles the pinned modified library under a private namespace instead of installing it as the global `switchbot` package. The official integration can retain its own dependency. The existing `switchbot_enhanced` domain and action names remain unchanged.

Direct weather values and display-source control originate from RReverser's fork; they are retained rather than newly invented in this release.

</details>

## Acknowledgments

This project builds on the work of:

- [Mathis Müller](https://github.com/mathismueller/ha-switchbot), author of the original enhanced integration.
- [RReverser](https://github.com/RReverser/ha-switchbot), whose fork and [modified PySwitchbot library](https://github.com/RReverser/pySwitchbot) provide direct weather and display-source functionality.
- [Home Assistant Core](https://github.com/home-assistant/core), particularly the original SwitchBot integration authors and maintainers: Daniel Hjelseth Høyer, RenierM26, murtas, Eloston, dsypniewski, zerzhang and other contributors.
- [PySwitchbot](https://github.com/sblibs/pySwitchbot), originally authored by Daniel Hjelseth Høyer. Special thanks to [meuxx](https://github.com/sblibs/pySwitchbot/issues/581) and [ahrmn](https://github.com/sblibs/pySwitchbot/pull/559) for community protocol research and contributions.

This independent fork focuses on dependency isolation, compatibility and documentation. Parts of the upstream project and this fork were developed with coding-agent assistance. It is not affiliated with or supported by SwitchBot, Inc. or the Home Assistant project.

## License

The integration is licensed under the [Apache License 2.0](LICENSE). The bundled PySwitchbot library retains its original [MIT license](custom_components/switchbot_enhanced/_vendor/LICENSE). See [fork maintenance](docs/FORK.md) and [vendored dependency details](custom_components/switchbot_enhanced/_vendor/README.md) for the pinned source revision.
