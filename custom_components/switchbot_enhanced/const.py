# SPDX-License-Identifier: Apache-2.0
# Modified for SwitchBot Meter Pro Enhanced by Robin Erhardt and contributors.
# Based on the upstream Home Assistant SwitchBot integration and its forks; see NOTICE.

"""Constants for the switchbot_enhanced integration.

Meter Pro / Meter Pro CO2 only. Other SwitchBot device families are handled
by the core ``switchbot`` integration; the shared BLE library (``switchbot``
package) is intentionally left untouched.
"""

from enum import StrEnum

from custom_components.switchbot_enhanced._vendor import switchbot
from custom_components.switchbot_enhanced._vendor.switchbot import SwitchbotModel

DOMAIN = "switchbot_enhanced"
MANUFACTURER = "switchbot"

# Config Attributes

DEFAULT_NAME = "Switchbot"


class SupportedModels(StrEnum):
    """Switchbot models supported by this integration."""

    METER_PRO = "meter_pro"
    METER_PRO_CO2 = "meter_pro_co2"


CONNECTABLE_SUPPORTED_MODEL_TYPES = {
    SwitchbotModel.METER_PRO: SupportedModels.METER_PRO,
    SwitchbotModel.METER_PRO_CO2: SupportedModels.METER_PRO_CO2,
}

NON_CONNECTABLE_SUPPORTED_MODEL_TYPES: dict[SwitchbotModel, SupportedModels] = {}

SUPPORTED_MODEL_TYPES = (
    CONNECTABLE_SUPPORTED_MODEL_TYPES | NON_CONNECTABLE_SUPPORTED_MODEL_TYPES
)

# Meter Pro / CO2 are not encrypted devices.
ENCRYPTED_MODELS: set[SwitchbotModel] = set()

ENCRYPTED_SWITCHBOT_MODEL_TO_CLASS: dict[
    SwitchbotModel, switchbot.SwitchbotEncryptedDevice
] = {}

HASS_SENSOR_TYPE_TO_SWITCHBOT_MODEL = {
    str(v): k for k, v in SUPPORTED_MODEL_TYPES.items()
}

# Legacy migration input; new entries use the product-specific types.
DEPRECATED_SENSOR_TYPE_HYGROMETER_CO2 = "hygrometer_co2"

# Config Defaults
DEFAULT_RETRY_COUNT = 3

# Config Options
CONF_RETRY_COUNT = "retry_count"
CONF_KEY_ID = "key_id"
CONF_ENCRYPTION_KEY = "encryption_key"
CONF_WEATHER_SYNC_ENABLED = "weather_sync_enabled"
CONF_AUTO_DISPLAY_ICON = "auto_display_icon"
DEFAULT_AUTO_DISPLAY_ICON = True
CONF_WEATHER_ENTITY = "weather_entity"
CONF_WEATHER_USB_INTERVAL = "weather_usb_interval"
CONF_DISPLAY_ROTATION_INTERVAL = "display_rotation_interval"
DEFAULT_WEATHER_USB_INTERVAL = 15
CONF_WEATHER_UPDATE_INTERVAL = "weather_update_interval"
CONF_WEATHER_STALE_AFTER = "weather_stale_after"
CONF_WEATHER_SYNC_CLOCK = "weather_sync_clock"
CONF_WEATHER_RESTORE_SOURCE = "weather_restore_source"

DEFAULT_WEATHER_UPDATE_INTERVAL = 60
DEFAULT_WEATHER_STALE_AFTER = 180
DEFAULT_WEATHER_SYNC_CLOCK = True
DEFAULT_WEATHER_RESTORE_SOURCE = False


CONF_CLOCK_TIME_ZONE = "clock_time_zone"
CONF_CLOCK_INTERVAL = "clock_sync_interval"


def clock_options(options):
    """Preserve the effective clock schedule of entries using the former weather timer."""
    enabled = options.get(CONF_WEATHER_SYNC_CLOCK, DEFAULT_WEATHER_SYNC_CLOCK)
    if CONF_CLOCK_INTERVAL in options:
        return enabled, options[CONF_CLOCK_INTERVAL]
    if CONF_WEATHER_SYNC_CLOCK not in options:
        return DEFAULT_WEATHER_SYNC_CLOCK, DEFAULT_WEATHER_UPDATE_INTERVAL
    legacy_enabled = bool(enabled and options.get(CONF_WEATHER_SYNC_ENABLED)
                          and options.get(CONF_WEATHER_ENTITY))
    if legacy_enabled:
        return True, options.get(CONF_WEATHER_UPDATE_INTERVAL, DEFAULT_WEATHER_UPDATE_INTERVAL)
    return False, DEFAULT_WEATHER_UPDATE_INTERVAL
