"""Services for the SwitchBot Meter Pro integration."""

import contextlib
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

    if call.hass:
        with contextlib.suppress(Exception):
            if ble_device := bluetooth.async_ble_device_from_address(
                call.hass, coordinator.ble_device.address, connectable=True
            ):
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
        await coordinator.forget_slot(call.data.get(ATTR_SLOT, 1))
        await coordinator.device.set_external_sensor_mac(
            mac_address=mac_address,
            slot=slot,
            switch_display=switch_display,
        )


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
        await coordinator.forget_slot(call.data.get(ATTR_SLOT, 1))
        mac = call.data.get(ATTR_MAC_ADDRESS, "")
        if source_str == "outdoor_meter" and not mac:
            settings = await coordinator.device.get_device_settings()
            mac = settings.get(f"external_sensor_mac_{call.data[ATTR_SLOT]}")
            if not mac:
                raise ServiceValidationError("Pair an Outdoor Meter or supply its MAC address")
        await coordinator.device.set_display_source(
            slot=call.data[ATTR_SLOT],
            source=SOURCE_MAP[source_str],
            outdoor_icon=call.data.get(
                ATTR_OUTDOOR_ICON, source_str in ("outdoor_meter", "local_weather")
            ),
            mac_address=mac,
        )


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
        raise ServiceValidationError("This setting is unavailable on this model")
    async with coordinator.display_lock:
        ble = bluetooth.async_ble_device_from_address(
            call.hass, coordinator.ble_device.address, connectable=True
        )
        if not ble or coordinator.unloading:
            raise ServiceValidationError("Device is unavailable")
        coordinator.device._device = ble
        yield coordinator.device


async def async_set_usb_interval(call: ServiceCall) -> None:
    """Change the USB-powered interval and verify the resulting setting."""
    seconds = call.data["seconds"]
    async with _connected_meter(call, switchbot.SwitchbotMeterProCO2) as device:
        await device.set_co2_update_interval_plugged(seconds)
        if await device.get_co2_update_interval_plugged() != seconds:
            raise ServiceValidationError("Meter did not confirm the USB interval")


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
        raise ServiceValidationError("Use increasing boundaries in steps of 100 ppm")
    entry = _async_get_switchbot_entry_for_device_id(call.hass, call.data[ATTR_DEVICE_ID])
    coordinator = entry.runtime_data
    device = coordinator.device
    if not isinstance(device, switchbot.SwitchbotMeterProCO2):
        raise ServiceValidationError("CO2 alarms require Meter Pro CO2")
    async with coordinator.display_lock:
        ble = bluetooth.async_ble_device_from_address(
            call.hass, coordinator.ble_device.address, connectable=True
        )
        if not ble or coordinator.unloading:
            raise ServiceValidationError("Device is unavailable")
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
        raise ServiceValidationError("History preview requires Meter Pro CO2")
    async with coordinator.display_lock:
        ble = bluetooth.async_ble_device_from_address(call.hass, coordinator.ble_device.address, connectable=True)
        if not ble or coordinator.unloading:
            raise ServiceValidationError("Device is unavailable")
        device._device = ble
        meta = await device.get_history_range()
        count = min(call.data["limit"], meta["total_records"])
        records = []
        if count and (meta["step_seconds"] <= 0 or meta["start_time"] > meta["end_time"]):
            raise ServiceValidationError("Invalid history range")
        for index in range(0, count, 4):
            size = min(4, count - index)
            page = await device.get_history_page(index, size)
            if len(page) not in (9, 18) or len(page) // 9 * 2 < size:
                raise ServiceValidationError("Incomplete history page")
            records.extend(parse_history_chunk(page, meta["start_time"], meta["step_seconds"], index)[:size])
        if any(row["humidity"] > 100 or row["timestamp"] > meta["end_time"] for row in records):
            raise ServiceValidationError("History data falls outside expected bounds")
        return {"range": meta, "records": records}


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
    hass.services.async_register(
        DOMAIN, "meter_pro_read_history", async_read_history,
        schema=vol.Schema({vol.Required(ATTR_DEVICE_ID): cv.string,
                           vol.Optional("limit", default=16): vol.All(vol.Coerce(int), vol.Range(min=1, max=64))}),
        supports_response=SupportsResponse.ONLY,
    )
