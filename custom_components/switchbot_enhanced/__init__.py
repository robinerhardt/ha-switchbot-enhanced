# SPDX-License-Identifier: Apache-2.0
# Modified for SwitchBot Meter Pro Enhanced by Robin Erhardt and contributors.
# Based on the upstream Home Assistant SwitchBot integration and its forks; see NOTICE.

"""Support for Switchbot devices."""

import logging
from typing import Any

from custom_components.switchbot_enhanced._vendor import switchbot
from homeassistant.components import bluetooth
try:
    from homeassistant.components.bluetooth import BluetoothReachabilityIntent
except ImportError:
    from enum import StrEnum
    class BluetoothReachabilityIntent(StrEnum):
        CONNECTION = "connection"
        PASSIVE_ADVERTISEMENT = "passive_advertisement"


from homeassistant.config_entries import ConfigEntry
from homeassistant.const import (
    CONF_ADDRESS,
    CONF_MAC,
    CONF_NAME,
    CONF_PASSWORD,
    CONF_SENSOR_TYPE,
    Platform,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryNotReady
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.helpers.typing import ConfigType


def _get_reachability_reason(hass: HomeAssistant, address: str, intent: Any) -> str:
    """Return reachability diagnostics or fallback reason."""
    if hasattr(bluetooth, "async_address_reachability_diagnostics"):
        return bluetooth.async_address_reachability_diagnostics(hass, address, intent)
    return "Device not found"

from .const import (
    CONF_CLOCK_TIME_ZONE,
    CONF_ENCRYPTION_KEY,
    CONF_KEY_ID,
    CONF_RETRY_COUNT,
    CONNECTABLE_SUPPORTED_MODEL_TYPES,
    DEFAULT_RETRY_COUNT,
    DEPRECATED_SENSOR_TYPE_HYGROMETER_CO2,
    DOMAIN,
    ENCRYPTED_MODELS,
    HASS_SENSOR_TYPE_TO_SWITCHBOT_MODEL,
    NON_CONNECTABLE_SUPPORTED_MODEL_TYPES,
    SupportedModels,
)
from .coordinator import SwitchbotConfigEntry, SwitchbotDataUpdateCoordinator
from .services import async_setup_services
from .weather_sync import async_setup_clock_sync, async_setup_weather_sync, async_update_clock

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


PLATFORMS_BY_TYPE = {
    SupportedModels.METER_PRO.value: [
        Platform.BINARY_SENSOR,
        Platform.BUTTON,
        Platform.NUMBER,
        Platform.SELECT,
        Platform.SENSOR,
        Platform.SWITCH,
    ],
    SupportedModels.METER_PRO_CO2.value: [
        Platform.BINARY_SENSOR,
        Platform.BUTTON,
        Platform.NUMBER,
        Platform.SELECT,
        Platform.SENSOR,
        Platform.SWITCH,
    ],
}
CLASS_BY_DEVICE = {
    SupportedModels.METER_PRO.value: switchbot.SwitchbotMeterPro,
    SupportedModels.METER_PRO_CO2.value: switchbot.SwitchbotMeterProCO2,
}


_LOGGER = logging.getLogger(__name__)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up the Switchbot Devices component."""
    async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: SwitchbotConfigEntry) -> None:
    """Set up Switchbot from a config entry."""
    assert entry.unique_id is not None
    if CONF_ADDRESS not in entry.data and CONF_MAC in entry.data:
        # Bleak uses addresses not mac addresses which are actually
        # UUIDs on some platforms (MacOS).
        mac = entry.data[CONF_MAC]
        if "-" not in mac:
            mac = dr.format_mac(mac)
        hass.config_entries.async_update_entry(
            entry,
            data={**entry.data, CONF_ADDRESS: mac},
        )

    sensor_type: str = entry.data[CONF_SENSOR_TYPE]
    switchbot_model = HASS_SENSOR_TYPE_TO_SWITCHBOT_MODEL[sensor_type]
    # connectable means we can make connections to the device
    connectable = (
        switchbot_model in CONNECTABLE_SUPPORTED_MODEL_TYPES
        and switchbot_model not in NON_CONNECTABLE_SUPPORTED_MODEL_TYPES
    )
    address: str = entry.data[CONF_ADDRESS]

    await switchbot.close_stale_connections_by_address(address)

    ble_device = bluetooth.async_ble_device_from_address(
        hass, address.upper(), connectable
    )
    if not ble_device:
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN,
            translation_key="device_not_found_error",
            translation_placeholders={
                "sensor_type": sensor_type,
                "address": address,
                "reason": _get_reachability_reason(
                    hass,
                    address.upper(),
                    BluetoothReachabilityIntent.CONNECTION
                    if connectable
                    else BluetoothReachabilityIntent.PASSIVE_ADVERTISEMENT,
                ),
            },
        )

    cls = CLASS_BY_DEVICE.get(sensor_type, switchbot.SwitchbotDevice)
    if switchbot_model in ENCRYPTED_MODELS:
        try:
            device = cls(
                device=ble_device,
                key_id=entry.data.get(CONF_KEY_ID),
                encryption_key=entry.data.get(CONF_ENCRYPTION_KEY),
                retry_count=entry.options[CONF_RETRY_COUNT],
                model=switchbot_model,
            )
        except ValueError as error:
            raise ConfigEntryNotReady(
                translation_domain=DOMAIN,
                translation_key="value_error",
                translation_placeholders={"error": str(error)},
            ) from error
    else:
        device = cls(
            device=ble_device,
            password=entry.data.get(CONF_PASSWORD),
            retry_count=entry.options[CONF_RETRY_COUNT],
        )

    coordinator = entry.runtime_data = SwitchbotDataUpdateCoordinator(
        hass,
        _LOGGER,
        ble_device,
        device,
        entry.unique_id,
        entry.data.get(CONF_NAME, entry.title),
        connectable,
        switchbot_model,
        entry,
    )
    await coordinator.load_slots()
    entry.async_on_unload(coordinator.async_start())
    if not await coordinator.async_wait_ready():
        raise ConfigEntryNotReady(
            translation_domain=DOMAIN,
            translation_key="advertising_state_error",
            translation_placeholders={"address": address},
        )

    previous_clock_zone = entry.options.get(CONF_CLOCK_TIME_ZONE, "")

    async def options_updated(hass: HomeAssistant, entry: SwitchbotConfigEntry) -> None:
        await _async_update_listener(hass, entry, previous_clock_zone)

    entry.async_on_unload(entry.add_update_listener(options_updated))
    await hass.config_entries.async_forward_entry_setups(
        entry, PLATFORMS_BY_TYPE[sensor_type]
    )
    if cancel_clock := async_setup_clock_sync(hass, coordinator):
        entry.async_on_unload(cancel_clock)
    if unsubscribe := async_setup_weather_sync(hass, coordinator):
        entry.async_on_unload(unsubscribe)


async def async_migrate_entry(
    hass: HomeAssistant, entry: SwitchbotConfigEntry
) -> None:
    """Migrate old entry."""
    version = entry.version
    minor_version = entry.minor_version
    _LOGGER.debug("Migrating from version %s.%s", version, minor_version)

    if version == 1:
        new_options: dict[str, Any] = {**entry.options}
        new_data: dict[str, Any] = {**entry.data}

        if CONF_RETRY_COUNT not in new_options:
            new_options[CONF_RETRY_COUNT] = DEFAULT_RETRY_COUNT

        if entry.data.get(CONF_SENSOR_TYPE) == DEPRECATED_SENSOR_TYPE_HYGROMETER_CO2:
            new_data[CONF_SENSOR_TYPE] = SupportedModels.METER_PRO_CO2

        hass.config_entries.async_update_entry(
            entry,
            data=new_data,
            options=new_options,
            version=2,
            minor_version=1,
        )
        _LOGGER.debug("Migration to version 2.1 successful")


async def _async_update_listener(
    hass: HomeAssistant, entry: SwitchbotConfigEntry, previous_clock_zone: str
) -> None:
    """Reload options and write the clock once if its zone changed."""
    clock_zone_changed = entry.options.get(CONF_CLOCK_TIME_ZONE, "") != previous_clock_zone
    if await hass.config_entries.async_reload(entry.entry_id) and clock_zone_changed:
        await async_update_clock(hass, entry.runtime_data, apply_zone=True)


async def async_unload_entry(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Unload a config entry."""
    sensor_type = entry.data[CONF_SENSOR_TYPE]
    await hass.config_entries.async_unload_platforms_or_raise(
        entry, PLATFORMS_BY_TYPE[sensor_type]
    )
    coordinator = entry.runtime_data
    coordinator.unloading = True
    async with coordinator.display_lock:
        pass  # Drain any timer tick before HA sets up the replacement entry.
