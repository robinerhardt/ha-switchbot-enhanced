"""Optional, conservative weather synchronization for Meter Pro CO2."""

from __future__ import annotations

from datetime import datetime, timedelta
import logging
from math import gcd
from typing import Any

from custom_components.switchbot_enhanced._vendor import switchbot
from custom_components.switchbot_enhanced._vendor.switchbot import MeterProDisplaySource

from custom_components.switchbot_enhanced._vendor.switchbot.devices.meter_pro import (
    _encode_weather_humidity,
    _encode_weather_temperature,
)

from homeassistant.components import bluetooth
from homeassistant.const import UnitOfTemperature
from homeassistant.core import CoreState, HomeAssistant, callback
from homeassistant.exceptions import ServiceValidationError
from homeassistant.helpers.event import async_track_time_interval
from homeassistant.helpers.start import async_at_started
from homeassistant.util import dt as dt_util
from homeassistant.util.unit_conversion import TemperatureConverter

from .const import (
    DOMAIN,
    CONF_WEATHER_ENTITY,
    CONF_CLOCK_TIME_ZONE,
    CONF_WEATHER_RESTORE_SOURCE,
    CONF_WEATHER_STALE_AFTER,
    clock_options,
    CONF_WEATHER_SYNC_ENABLED,
    CONF_WEATHER_UPDATE_INTERVAL,
    CONF_WEATHER_USB_INTERVAL,
    CONF_DISPLAY_ROTATION_INTERVAL,
    DEFAULT_WEATHER_USB_INTERVAL,
    DEFAULT_WEATHER_UPDATE_INTERVAL,
    CONF_AUTO_DISPLAY_ICON,
    DEFAULT_AUTO_DISPLAY_ICON,
)
from .coordinator import SwitchbotDataUpdateCoordinator

_LOGGER = logging.getLogger(__name__)

CONDITION_ICONS = {
    "sunny": switchbot.MeterProWeatherIcon.SUNNY,
    "fog": switchbot.MeterProWeatherIcon.CLOUDY,
    "windy-variant": switchbot.MeterProWeatherIcon.CLOUDY,
    "hail": switchbot.MeterProWeatherIcon.RAINY,
    "clear-night": switchbot.MeterProWeatherIcon.NONE,
    "partlycloudy": switchbot.MeterProWeatherIcon.PARTLY_CLOUDY,
    "cloudy": switchbot.MeterProWeatherIcon.CLOUDY,
    "rainy": switchbot.MeterProWeatherIcon.RAINY,
    "pouring": switchbot.MeterProWeatherIcon.POURING,
    "lightning-rainy": switchbot.MeterProWeatherIcon.POURING,
    "snowy": switchbot.MeterProWeatherIcon.SNOWY,
    "snowy-rainy": switchbot.MeterProWeatherIcon.SNOWY,
}


def automatic_weather_enabled(coordinator: SwitchbotDataUpdateCoordinator) -> bool:
    """Return whether a configured weather entity controls the meter."""
    options = coordinator.config_entry.options
    return bool(options.get(CONF_WEATHER_ENTITY) and options.get(CONF_WEATHER_SYNC_ENABLED, True))


def require_manual_weather(coordinator: SwitchbotDataUpdateCoordinator) -> None:
    """Reject manual writes while Home Assistant owns the weather data."""
    if automatic_weather_enabled(coordinator):
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="weather_controlled_automatically"
        )


def weather_values(
    attributes: dict[str, Any], temperature_unit: str
) -> dict[str, Any]:
    """Convert valid Home Assistant weather attributes into library values."""
    values: dict[str, Any] = {}
    condition = attributes.get("condition")
    if isinstance(condition, str) and condition in CONDITION_ICONS:
        values["icon"] = CONDITION_ICONS[condition]

    temperature = attributes.get("temperature")
    if isinstance(temperature, (int, float)) and not isinstance(temperature, bool):
        unit = attributes.get("temperature_unit", temperature_unit)
        try:
            converted = TemperatureConverter.convert(
                float(temperature), unit, UnitOfTemperature.CELSIUS
            )
            if -127.9 <= converted <= 127.9:
                values["temperature_c"] = converted
        except (TypeError, ValueError):
            pass

    humidity = attributes.get("humidity")
    if (
        isinstance(humidity, (int, float))
        and not isinstance(humidity, bool)
        and 1 <= humidity <= 99
    ):
        values["humidity"] = float(humidity)
    return values


class WeatherSynchronizer:
    """Run optional weather updates without overlapping timer calls."""

    def __init__(self, hass: HomeAssistant, coordinator: SwitchbotDataUpdateCoordinator):
        self.hass = hass
        self.coordinator = coordinator
        self.options = coordinator.config_entry.options
        self._running = False
        self.last_attempt: datetime | None = None
        self._confirmed_weather: dict[str, Any] = {}
        reference = getattr(coordinator, "weather_reference", None)
        source = self.options.get(CONF_WEATHER_ENTITY)
        self.last_good = (
            reference if isinstance(reference, datetime) and coordinator.weather_source == source
            else dt_util.utcnow()
        )

    def _usb_powered(self) -> bool:
        """Use the advertised power status without making another BLE request."""
        return self.coordinator.device.parsed_data.get("power_type_c") is True

    async def async_update_if_due(self, now: datetime) -> None:
        """Apply the upload interval for the current power source."""
        battery_interval = self.options.get(CONF_WEATHER_UPDATE_INTERVAL, DEFAULT_WEATHER_UPDATE_INTERVAL)
        usb_interval = self.options.get(CONF_WEATHER_USB_INTERVAL, DEFAULT_WEATHER_USB_INTERVAL)
        interval = usb_interval if self._usb_powered() else battery_interval
        if self.last_attempt is not None and now - self.last_attempt < timedelta(minutes=interval, seconds=-1):
            return
        if not self._running and self.hass.state is CoreState.running:
            self.last_attempt = now
            await self.async_update(now)

    def _weather_snapshot(self) -> tuple[dict[str, Any], datetime | None]:
        """Get the most recent usable snapshot provided by the weather entity."""
        entity_id = self.options.get(CONF_WEATHER_ENTITY)
        state = self.hass.states.get(entity_id) if entity_id else None
        if state is None or state.state in ("unknown", "unavailable"):
            return {}, None
        values = weather_values(
            {**state.attributes, "condition": state.state},
            self.hass.config.units.temperature_unit,
        )
        return values, getattr(state, "last_reported", state.last_updated) if values else None

    async def _send_weather(self, device: Any, values: dict[str, Any], *, verify: bool) -> None:
        """Skip redundant uploads at display changes, comparing the encoded values."""
        encoded = dict(values)
        if "temperature_c" in values:
            encoded["temperature_c"] = _encode_weather_temperature(values["temperature_c"])
        if "humidity" in values:
            encoded["humidity"] = _encode_weather_humidity(values["humidity"])
        if verify or any(self._confirmed_weather.get(key) != value for key, value in encoded.items()):
            # A failed write may have reached the device. Trust only verified results.
            self._confirmed_weather.clear()
            await device.set_weather(**values)
            self._confirmed_weather.update(encoded)

    async def async_rotate_display(self, now: datetime) -> None:
        """Alternate the lower display between local readings and fresh weather on USB."""
        if (
            self.hass.state is not CoreState.running
            or not self._usb_powered()
            or self.coordinator.display_lock.locked()
        ):
            return
        stale_after = timedelta(minutes=self.options.get(CONF_WEATHER_STALE_AFTER, 180))
        async with self.coordinator.display_lock:
            if self.hass.state is not CoreState.running or self.coordinator.unloading or not self._usb_powered():
                return
            ble_device = bluetooth.async_ble_device_from_address(
                self.hass, self.coordinator.ble_device.address, connectable=True
            )
            if ble_device is None:
                return
            device = self.coordinator.device
            device._device = ble_device
            try:
                settings = await device.get_device_settings()
                slots = settings.get("display_slots", [])
                if len(slots) < 2:
                    return
                current = slots[1]
                if (
                    current.get("source") is MeterProDisplaySource.SENSOR
                    and settings.get("external_sensor_mac_2")
                ):
                    return
                target = {
                    MeterProDisplaySource.SENSOR: MeterProDisplaySource.LOCAL_WEATHER,
                    MeterProDisplaySource.LOCAL_WEATHER: MeterProDisplaySource.SENSOR,
                }.get(current.get("source"))
                if target is None:
                    return
                if target is MeterProDisplaySource.LOCAL_WEATHER:
                    values, reported = self._weather_snapshot()
                    if reported is None or now - reported >= stale_after:
                        return
                    await self._send_weather(device, values, verify=False)
                outdoor = current.get("outdoor_icon", False)
                if self.options.get(CONF_AUTO_DISPLAY_ICON, DEFAULT_AUTO_DISPLAY_ICON):
                    outdoor = target is MeterProDisplaySource.LOCAL_WEATHER
                await device.set_display_source(slot=2, source=target, outdoor_icon=outdoor)
            except Exception:
                _LOGGER.warning("Could not rotate display for %s", self.coordinator.device_name, exc_info=True)

    async def async_update(self, now: datetime) -> None:
        """Read Home Assistant state and apply one guarded device update."""
        if self._running or self.hass.state is not CoreState.running:
            return
        self._running = True
        try:
            async with self.coordinator.display_lock:
                if self.coordinator.unloading is True or self.hass.state is not CoreState.running:
                    return
                device = self.coordinator.device
                if not isinstance(device, switchbot.SwitchbotMeterProCO2):
                    return
                ble_device = bluetooth.async_ble_device_from_address(
                    self.hass, self.coordinator.ble_device.address, connectable=True
                )
                if ble_device is None:
                    return
                device._device = ble_device

                entity_id = self.options.get(CONF_WEATHER_ENTITY)
                stale_after = timedelta(minutes=self.options.get(CONF_WEATHER_STALE_AFTER, 180))
                values, reported = self._weather_snapshot()
                if reported is not None:
                    self.last_good = reported
                if (getattr(self.coordinator, "weather_reference", None) != self.last_good
                        or self.coordinator.weather_source != entity_id):
                    self.coordinator.weather_reference = self.last_good
                    self.coordinator.weather_source = entity_id
                    await self.coordinator.save_slots()
                if now - self.last_good >= stale_after:
                    await self._async_hide_weather_slots(device)
                elif values:
                    await self._send_weather(device, values, verify=True)
                    await self._async_restore_weather_slots(device)

        except Exception:  # noqa: BLE001 - a timer must not break integration setup
            _LOGGER.warning(
                "Weather sync failed for %s", self.coordinator.device_name, exc_info=True
            )
        finally:
            self._running = False

    async def _async_hide_weather_slots(self, device: Any) -> None:
        """Hide stale weather by changing only slots currently using local weather."""
        settings = await device.get_device_settings()
        slots = settings.get("display_slots", [])
        for index, slot in enumerate(slots, start=1):
            if slot.get("source") is MeterProDisplaySource.LOCAL_WEATHER:
                await device.set_display_source(
                    slot=index,
                    source=MeterProDisplaySource.NONE,
                    outdoor_icon=bool(slot.get("outdoor_icon")),
                )

                if self.options.get(CONF_WEATHER_RESTORE_SOURCE):
                    self.coordinator.hidden_slots[index] = slot.copy()
                    await self.coordinator.save_slots()

    async def _async_restore_weather_slots(self, device: Any) -> None:
        """Restore sources only when the user explicitly opted in."""
        if not self.options.get(CONF_WEATHER_RESTORE_SOURCE, False):
            return
        hidden = self.coordinator.hidden_slots
        if hidden:
            current = (await device.get_device_settings()).get("display_slots", [])
            for index, slot in list(hidden.items()):
                if len(current) < index:
                    continue
                if current[index - 1] == {**slot, "source": MeterProDisplaySource.NONE}:
                    await device.set_display_source(slot=index, **slot)
                del hidden[index]
                await self.coordinator.save_slots()

def clock_offset(now: datetime, time_zone: str = "") -> tuple[int, int]:
    """Get the selected zone's offset, including daylight saving time."""
    zone = dt_util.get_time_zone(time_zone) if time_zone else None
    local = now.astimezone(zone) if zone else dt_util.as_local(now)
    minutes = int((local.utcoffset() or timedelta()).total_seconds() // 60)
    return divmod(minutes, 60)


async def _async_sync_clock(device: Any, time_zone: str = "") -> None:
    """Correct device clock only when it is materially out of sync."""
    started = int(dt_util.utcnow().timestamp())
    current = await device.get_datetime_epoch()
    now = dt_util.utcnow()
    timestamp = int(now.timestamp())
    offset_hours, minute_remainder = clock_offset(now, time_zone)
    # The device may have sampled its clock anywhere within the BLE read.
    device_time = current["timestamp"]
    minimum_drift = max(started - device_time, device_time - timestamp, 0)
    if minimum_drift < 60 and current["utc_offset_hours"] == offset_hours:
        return
    await device.set_datetime(timestamp, offset_hours, minute_remainder)


async def async_update_clock(
    hass: HomeAssistant, coordinator: SwitchbotDataUpdateCoordinator, *, apply_zone: bool = False
) -> None:
    """Check the device clock or apply a newly selected zone immediately."""
    if hass.state is not CoreState.running:
        return
    async with coordinator.display_lock:
        if coordinator.unloading or hass.state is not CoreState.running:
            return
        device = coordinator.device
        ble = bluetooth.async_ble_device_from_address(
            hass, coordinator.ble_device.address, connectable=True
        )
        if ble is None:
            if apply_zone:
                _LOGGER.warning("Could not apply the new clock time zone for %s: Bluetooth is unavailable", coordinator.device_name)
            return
        device._device = ble
        time_zone = coordinator.config_entry.options.get(CONF_CLOCK_TIME_ZONE, "")
        try:
            if apply_zone:
                now = dt_util.utcnow()
                await device.set_datetime(int(now.timestamp()), *clock_offset(now, time_zone))
            else:
                await _async_sync_clock(device, time_zone)
        except Exception:
            _LOGGER.warning("Clock sync failed for %s", coordinator.device_name, exc_info=True)


@callback
def async_setup_clock_sync(hass, coordinator):
    """Schedule independent clock checks for either meter model."""
    enabled, interval = clock_options(coordinator.config_entry.options)
    if not enabled or not isinstance(coordinator.device, switchbot.SwitchbotMeterPro):
        return None
    if not isinstance(interval, int) or not 5 <= interval <= 1440:
        return None

    async def check_clock(_now):
        await async_update_clock(hass, coordinator)

    return async_track_time_interval(hass, check_clock, timedelta(minutes=interval))


@callback
def async_setup_weather_sync(
    hass: HomeAssistant, coordinator: SwitchbotDataUpdateCoordinator
) -> Any | None:
    """Start the configured timer and return an unload callback."""
    options = coordinator.config_entry.options
    if not automatic_weather_enabled(coordinator):
        return None
    if not isinstance(coordinator.device, switchbot.SwitchbotMeterProCO2):
        return None
    battery_interval = options.get(CONF_WEATHER_UPDATE_INTERVAL, DEFAULT_WEATHER_UPDATE_INTERVAL)
    usb_interval = options.get(CONF_WEATHER_USB_INTERVAL, DEFAULT_WEATHER_USB_INTERVAL)
    if any(not isinstance(value, int) or not 5 <= value <= 1440 for value in (battery_interval, usb_interval)):
        _LOGGER.warning("Ignoring invalid weather sync intervals: %r, %r", battery_interval, usb_interval)
        return None

    synchronizer = WeatherSynchronizer(hass, coordinator)

    @callback
    def start(_hass: HomeAssistant) -> None:
        coordinator.config_entry.async_create_background_task(
            hass, synchronizer.async_update_if_due(dt_util.utcnow()), "switchbot initial weather sync"
        )

    cancellers = [
        async_at_started(hass, start),
        async_track_time_interval(
            hass, synchronizer.async_update_if_due, timedelta(minutes=gcd(battery_interval, usb_interval))
        ),
    ]
    rotation = options.get(CONF_DISPLAY_ROTATION_INTERVAL, 0)
    if isinstance(rotation, int) and 1 <= rotation <= 1440:
        cancellers.append(async_track_time_interval(
            hass, synchronizer.async_rotate_display, timedelta(minutes=rotation)
        ))

    def unsubscribe() -> None:
        for cancel in cancellers:
            cancel()

    return unsubscribe
