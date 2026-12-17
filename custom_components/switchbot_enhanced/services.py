# SPDX-License-Identifier: Apache-2.0
# Modified for SwitchBot Meter Pro Enhanced by Robin Erhardt and contributors.
# Based on the upstream Home Assistant SwitchBot integration and its forks; see NOTICE.

"""Services for the SwitchBot Meter Pro integration."""

import contextlib
import hashlib
import json
from datetime import UTC, datetime
from itertools import groupby
try:
    import probatio as vol
except ImportError:
    import voluptuous as vol

from custom_components.switchbot_enhanced._vendor import switchbot
from homeassistant.components import bluetooth
from homeassistant.const import ATTR_DEVICE_ID
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers import config_validation as cv, service

from ._vendor.switchbot.devices.meter_pro import parse_history_chunk
from .const import DOMAIN
from .coordinator import SwitchbotConfigEntry
from .weather_sync import require_manual_weather

SERVICE_SET_WEATHER = "meter_pro_set_weather"
SERVICE_SET_EXTERNAL_SENSOR_MAC = "meter_pro_set_external_sensor_mac"
SERVICE_SEND_RAW_COMMAND = "meter_pro_send_raw_command"
SERVICE_SET_DISPLAY_SOURCE = "meter_pro_set_display_source"

ATTR_ICON = "icon"
ATTR_TEMPERATURE = "temperature"
ATTR_HUMIDITY = "humidity"
ATTR_MAC_ADDRESS = "mac_address"
ATTR_SLOT = "slot"
ATTR_SWITCH_DISPLAY = "switch_display"
ATTR_COMMAND = "command"
ATTR_SOURCE = "source"
ATTR_OUTDOOR_ICON = "outdoor_icon"

ICON_MAP = {
    "none": 0,
    "sunny": 1,
    "partly_cloudy": 2,
    "cloudy": 3,
    "rainy": 4,
    "pouring": 5,
    "heavy_rain": 5,
    "snowy": 6,
    "light_snow": 6,
    "heavy_snow": 7,
}

SOURCE_MAP = {
    "none": switchbot.MeterProDisplaySource.NONE,
    "outdoor_meter": switchbot.MeterProDisplaySource.OUTDOOR_METER,
    "sensor": switchbot.MeterProDisplaySource.SENSOR,
    "local_weather": switchbot.MeterProDisplaySource.LOCAL_WEATHER,
}

SCHEMA_SET_WEATHER_SERVICE = vol.Schema(
    {
        vol.Required(ATTR_DEVICE_ID): cv.string,
        vol.Optional(ATTR_ICON): vol.In(list(ICON_MAP.keys())),
        vol.Optional(ATTR_TEMPERATURE): vol.Coerce(float),
        vol.Optional(ATTR_HUMIDITY): vol.Coerce(float),
    },
    extra=vol.ALLOW_EXTRA,
)

SCHEMA_SET_EXTERNAL_SENSOR_MAC_SERVICE = vol.Schema(
    {
        vol.Required(ATTR_DEVICE_ID): cv.string,
        vol.Required(ATTR_MAC_ADDRESS): cv.string,
        vol.Optional(ATTR_SLOT, default=1): vol.All(
            vol.Coerce(int), vol.In([1, 2])
        ),
        vol.Optional(ATTR_SWITCH_DISPLAY, default=True): cv.boolean,
    },
    extra=vol.ALLOW_EXTRA,
)

SCHEMA_SET_DISPLAY_SOURCE_SERVICE = vol.Schema(
    {
        vol.Required(ATTR_DEVICE_ID): cv.string,
        vol.Required(ATTR_SLOT): vol.All(vol.Coerce(int), vol.In([1, 2])),
        vol.Required(ATTR_SOURCE): vol.In(list(SOURCE_MAP.keys())),
        vol.Optional(ATTR_OUTDOOR_ICON): cv.boolean,
        vol.Optional(ATTR_MAC_ADDRESS, default=""): cv.string,
    },
    extra=vol.ALLOW_EXTRA,
)

SCHEMA_SEND_RAW_COMMAND_SERVICE = vol.Schema(
    {
        vol.Required(ATTR_DEVICE_ID): cv.string,
        vol.Required(ATTR_COMMAND): cv.string,
    },
    extra=vol.ALLOW_EXTRA,
)


@callback
def _async_get_switchbot_entry_for_device_id(
    hass: HomeAssistant, device_id: str
) -> SwitchbotConfigEntry:
    """Return the loaded SwitchBot config entry for a device id."""
    config_entry: SwitchbotConfigEntry
    _, config_entry = service.async_get_device_and_config_entry(hass, DOMAIN, device_id)
    return config_entry


async def async_meter_pro_set_weather(call: ServiceCall) -> None:
    """Push weather icon, temperature and humidity to Meter Pro."""
    device_id: str = call.data[ATTR_DEVICE_ID]
    icon_str: str | None = call.data.get(ATTR_ICON)

    entry = _async_get_switchbot_entry_for_device_id(call.hass, device_id)
    coordinator = entry.runtime_data
    # Weather commands are implemented by the vendored library only for CO2.
    if not isinstance(coordinator.device, switchbot.SwitchbotMeterProCO2):
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="weather_not_supported_device",
        )

    async with coordinator.display_lock:
        require_manual_weather(coordinator)
        ble_device = bluetooth.async_ble_device_from_address(
            call.hass, coordinator.ble_device.address, connectable=True
        )
        if ble_device is None or coordinator.unloading:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="device_unavailable")
        coordinator.device._device = ble_device
        await coordinator.device.set_weather(
            icon=ICON_MAP[icon_str] if icon_str is not None else None,
            temperature_c=call.data.get(ATTR_TEMPERATURE),
            humidity=call.data.get(ATTR_HUMIDITY),
        )


async def async_meter_pro_set_external_sensor_mac(call: ServiceCall) -> None:
    """Configure external sensor MAC address slot on Meter Pro."""
    device_id: str = call.data[ATTR_DEVICE_ID]
    mac_address: str = call.data[ATTR_MAC_ADDRESS]
    slot: int = call.data.get(ATTR_SLOT, 1)
    switch_display: bool = call.data.get(ATTR_SWITCH_DISPLAY, True)

    entry = _async_get_switchbot_entry_for_device_id(call.hass, device_id)
    coordinator = entry.runtime_data
    if not isinstance(coordinator.device, switchbot.SwitchbotMeterPro):
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="not_meter_pro_device",
        )

    if call.hass:
        with contextlib.suppress(Exception):
            if ble_device := bluetooth.async_ble_device_from_address(
                call.hass, coordinator.ble_device.address, connectable=True
            ):
                coordinator.device._device = ble_device

    async with coordinator.display_lock:
        await coordinator.device.set_external_sensor_mac(
            mac_address=mac_address,
            slot=slot,
            switch_display=switch_display,
        )
        if switch_display:
            await coordinator.forget_slot(slot)


async def async_meter_pro_set_display_source(call: ServiceCall) -> None:
    """Set the data source and IN/OUT icon of a Meter Pro display slot."""
    entry = _async_get_switchbot_entry_for_device_id(
        call.hass, call.data[ATTR_DEVICE_ID]
    )
    coordinator = entry.runtime_data
    if not isinstance(coordinator.device, switchbot.SwitchbotMeterPro):
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="not_meter_pro_device",
        )
    source_str: str = call.data[ATTR_SOURCE]
    if source_str == "local_weather" and not isinstance(coordinator.device, switchbot.SwitchbotMeterProCO2):
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="weather_not_supported_device")
    async with coordinator.display_lock:
        mac = call.data.get(ATTR_MAC_ADDRESS, "")
        if source_str == "outdoor_meter" and not mac:
            settings = await coordinator.device.get_device_settings()
            mac = settings.get(f"external_sensor_mac_{call.data[ATTR_SLOT]}")
            if not mac:
                raise ServiceValidationError(translation_domain=DOMAIN, translation_key="outdoor_meter_pair")
        await coordinator.device.set_display_source(
            slot=call.data[ATTR_SLOT],
            source=SOURCE_MAP[source_str],
            outdoor_icon=call.data.get(
                ATTR_OUTDOOR_ICON, source_str in ("outdoor_meter", "local_weather")
            ),
            mac_address=mac,
        )
        await coordinator.forget_slot(call.data[ATTR_SLOT])


async def async_meter_pro_send_raw_command(call: ServiceCall) -> ServiceResponse:
    """Send a raw hex command to a Meter Pro and return its raw response."""
    entry = _async_get_switchbot_entry_for_device_id(
        call.hass, call.data[ATTR_DEVICE_ID]
    )
    coordinator = entry.runtime_data
    if not isinstance(coordinator.device, switchbot.SwitchbotMeterPro):
        raise ServiceValidationError(
            translation_domain=DOMAIN,
            translation_key="not_meter_pro_device",
        )
    result = await coordinator.device._send_command(call.data[ATTR_COMMAND])
    return {"response": result.hex() if result is not None else None}


@contextlib.asynccontextmanager
async def _connected_meter(call, model):
    entry = _async_get_switchbot_entry_for_device_id(call.hass, call.data[ATTR_DEVICE_ID])
    coordinator = entry.runtime_data
    if not isinstance(coordinator.device, model):
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="unavailable_setting")
    async with coordinator.display_lock:
        ble = bluetooth.async_ble_device_from_address(
            call.hass, coordinator.ble_device.address, connectable=True
        )
        if not ble or coordinator.unloading:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="device_unavailable")
        coordinator.device._device = ble
        yield coordinator.device


async def async_set_usb_interval(call: ServiceCall) -> None:
    """Change the USB-powered interval and verify the resulting setting."""
    seconds = call.data["seconds"]
    async with _connected_meter(call, switchbot.SwitchbotMeterProCO2) as device:
        await device.set_co2_update_interval_plugged(seconds)
        if await device.get_co2_update_interval_plugged() != seconds:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="usb_interval_unconfirmed")


async def async_set_climate_alarm(call: ServiceCall) -> None:
    """Preserve the other channel under the same device lock."""
    async with _connected_meter(call, switchbot.SwitchbotMeterPro) as device:
        try:
            await device.set_climate_alarm(
                call.data["channel"], call.data["mode"], call.data["low"], call.data["high"]
            )
        except ValueError as err:
            raise ServiceValidationError(str(err)) from err


async def async_set_co2_alarm(call: ServiceCall) -> None:
    """Set both alarm boundaries and the mode in one transaction."""
    low = call.data["low_ppm"]
    high = call.data["high_ppm"]
    if low >= high or low % 100 or high % 100:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="co2_alarm_bounds")
    entry = _async_get_switchbot_entry_for_device_id(call.hass, call.data[ATTR_DEVICE_ID])
    coordinator = entry.runtime_data
    device = coordinator.device
    if not isinstance(device, switchbot.SwitchbotMeterProCO2):
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="co2_alarm_model")
    async with coordinator.display_lock:
        ble = bluetooth.async_ble_device_from_address(
            call.hass, coordinator.ble_device.address, connectable=True
        )
        if not ble or coordinator.unloading:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="device_unavailable")
        device._device = ble
        mode = call.data["mode"]
        await device.set_alert_co2(
            on=mode != "off", co2_low=low, co2_high=high, reverse=mode == "inside"
        )


async def async_read_history(call: ServiceCall) -> ServiceResponse:
    """Preview a bounded batch without changing recorder data or device settings."""
    entry = _async_get_switchbot_entry_for_device_id(call.hass, call.data[ATTR_DEVICE_ID])
    coordinator = entry.runtime_data
    device = coordinator.device
    if not isinstance(device, switchbot.SwitchbotMeterProCO2):
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="history_model")
    async with coordinator.display_lock:
        ble = bluetooth.async_ble_device_from_address(call.hass, coordinator.ble_device.address, connectable=True)
        if not ble or coordinator.unloading:
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="device_unavailable")
        device._device = ble
        meta = await device.get_history_range()
        offset = call.data.get("offset", 0)
        count = max(0, min(call.data["limit"], meta["total_records"] - offset, 65536 - offset))
        records = []
        if count and (meta["step_seconds"] <= 0 or meta["start_time"] > meta["end_time"]):
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="history_range")
        for index in range(offset, offset + count, 4):
            size = min(4, offset + count - index)
            page = await device.get_history_page(index, size)
            if len(page) not in (9, 18) or len(page) // 9 * 2 < size:
                raise ServiceValidationError(translation_domain=DOMAIN, translation_key="history_incomplete")
            records.extend(parse_history_chunk(page, meta["start_time"], meta["step_seconds"], index)[:size])
        if any(row["humidity"] > 100 or row["timestamp"] > meta["end_time"] for row in records):
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="history_bounds")
        payload = [call.data[ATTR_DEVICE_ID], meta["step_seconds"], records]
        token = hashlib.sha256(json.dumps(payload, sort_keys=True).encode()).hexdigest()
        return {"range": meta, "records": records, "preview_token": token}


def _complete_history_hours(records, step, now):
    """Include hours containing every expected sample on the device sampling grid."""
    hours = []
    if not 0 < step <= 3600:
        return hours
    for hour, group in groupby(records, key=lambda row: row["timestamp"] // 3600 * 3600):
        rows = list(group)
        if hour + 3600 > now or rows[0]["timestamp"] - step >= hour:
            continue
        if rows[-1]["timestamp"] + step < hour + 3600:
            continue
        expected = range(rows[0]["timestamp"], hour + 3600, step)
        if [row["timestamp"] for row in rows] != list(expected):
            continue
        if any(not (-20 <= row["temperature"] <= 80 and 0 <= row["humidity"] <= 100
                    and 400 <= row["co2"] <= 9999) for row in rows):
            raise ServiceValidationError(translation_domain=DOMAIN, translation_key="history_measurement")
        hours.append((datetime.fromtimestamp(hour, UTC), rows))
    return hours


async def async_import_history(call: ServiceCall) -> ServiceResponse:
    """Queue external statistics for a batch previously verified by the caller."""
    if "recorder" not in call.hass.config.components:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="history_recorder")
    preview = await async_read_history(call)
    if preview["preview_token"] != call.data["preview_token"]:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="history_changed")
    hours = _complete_history_hours(
        preview["records"], preview["range"]["step_seconds"], datetime.now(UTC).timestamp()
    )
    if not hours:
        raise ServiceValidationError(translation_domain=DOMAIN, translation_key="history_no_hour")
    from homeassistant.components.recorder.models import StatisticMeanType
    from homeassistant.components.recorder.statistics import async_add_external_statistics

    entry = _async_get_switchbot_entry_for_device_id(call.hass, call.data[ATTR_DEVICE_ID])
    ids = []
    for field, unit in (("temperature", "°C"), ("humidity", "%"), ("co2", "ppm")):
        statistic_id = f"{DOMAIN}:{entry.entry_id.lower()}_{field}"
        values = []
        for start, rows in hours:
            samples = [row[field] for row in rows]
            values.append({"start": start, "min": min(samples), "max": max(samples),
                           "mean": sum(samples) / len(samples), "mean_weight": len(samples)})
        async_add_external_statistics(call.hass, {
            "source": DOMAIN, "statistic_id": statistic_id,
            "name": f"{entry.title} history {field}", "unit_of_measurement": unit,
            "unit_class": "temperature" if field == "temperature" else None,
            "mean_type": StatisticMeanType.ARITHMETIC, "has_sum": False,
        }, values)
        ids.append(statistic_id)
    return {"hours_queued": len(hours), "statistic_ids": ids}


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Set up the services for the SwitchBot integration."""
    hass.services.async_register(
        DOMAIN, "meter_pro_set_usb_interval", async_set_usb_interval,
        schema=vol.Schema({vol.Required(ATTR_DEVICE_ID): cv.string,
                           vol.Required("seconds"): vol.All(int, vol.Range(min=1, max=65535))}),
    )
    hass.services.async_register(
        DOMAIN, "meter_pro_set_climate_alarm", async_set_climate_alarm,
        schema=vol.Schema({vol.Required(ATTR_DEVICE_ID): cv.string,
                           vol.Required("channel"): vol.In(["temperature", "humidity"]),
                           vol.Required("mode"): vol.In(["off", "inside", "outside"]),
                           vol.Required("low"): vol.Coerce(float),
                           vol.Required("high"): vol.Coerce(float)}),
    )
    boundary = vol.All(int, vol.Range(min=400, max=2000))
    hass.services.async_register(
        DOMAIN, "meter_pro_set_co2_alarm", async_set_co2_alarm,
        schema=vol.Schema({
            vol.Required(ATTR_DEVICE_ID): cv.string,
            vol.Required("low_ppm"): boundary,
            vol.Required("high_ppm"): boundary,
            vol.Required("mode"): vol.In(["off", "inside", "outside"]),
        }),
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_WEATHER,
        async_meter_pro_set_weather,
        schema=SCHEMA_SET_WEATHER_SERVICE,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_EXTERNAL_SENSOR_MAC,
        async_meter_pro_set_external_sensor_mac,
        schema=SCHEMA_SET_EXTERNAL_SENSOR_MAC_SERVICE,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SET_DISPLAY_SOURCE,
        async_meter_pro_set_display_source,
        schema=SCHEMA_SET_DISPLAY_SOURCE_SERVICE,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_SEND_RAW_COMMAND,
        async_meter_pro_send_raw_command,
        schema=SCHEMA_SEND_RAW_COMMAND_SERVICE,
        supports_response=SupportsResponse.ONLY,
    )
    history_fields = {
        vol.Required(ATTR_DEVICE_ID): cv.string,
        vol.Optional("limit", default=16): vol.All(int, vol.Range(min=1, max=64)),
        vol.Optional("offset", default=0): vol.All(int, vol.Range(min=0, max=65535)),
    }
    hass.services.async_register(
        DOMAIN, "meter_pro_read_history", async_read_history,
        schema=vol.Schema(history_fields), supports_response=SupportsResponse.ONLY,
    )
    hass.services.async_register(
        DOMAIN, "meter_pro_import_history", async_import_history,
        schema=vol.Schema({**history_fields, vol.Required("preview_token"): cv.string}),
        supports_response=SupportsResponse.ONLY,
    )
