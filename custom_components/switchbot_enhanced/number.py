# SPDX-License-Identifier: Apache-2.0
# Modified for SwitchBot Meter Pro Enhanced by Robin Erhardt and contributors.
# Based on the upstream Home Assistant SwitchBot integration and its forks; see NOTICE.

"""Number platform for SwitchBot Meter Pro devices."""

from datetime import timedelta
import logging
from typing import override

from custom_components.switchbot_enhanced._vendor import switchbot
from custom_components.switchbot_enhanced._vendor.switchbot.devices.meter_pro import MAX_TIME_OFFSET

from homeassistant.components.number import (
    NumberDeviceClass,
    NumberEntity,
    NumberEntityDescription,
    NumberMode,
)
PARTS_PER_MILLION: str = "ppm"

from homeassistant.const import (
    PERCENTAGE,
    EntityCategory,
    UnitOfTemperature,
    UnitOfTime,
)
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import DOMAIN
from .coordinator import SwitchbotConfigEntry, SwitchbotDataUpdateCoordinator
from .entity import SwitchbotConnectionPolledEntity, exception_handler
from .weather_sync import require_manual_weather

PARALLEL_UPDATES = 0
SCAN_INTERVAL = timedelta(days=7)
_LOGGER = logging.getLogger(__name__)
_SECONDS_IN_MINUTE = 60
_MAX_TIME_OFFSET_MINUTES = MAX_TIME_OFFSET // _SECONDS_IN_MINUTE


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SwitchbotConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up SwitchBot number platform."""
    coordinator = entry.runtime_data

    if isinstance(coordinator.device, switchbot.SwitchbotMeterPro):
        entities: list[NumberEntity] = [
            SwitchBotMeterProComfortColdNumber(coordinator),
            SwitchBotMeterProComfortHotNumber(coordinator),
            SwitchBotMeterProComfortDryNumber(coordinator),
            SwitchBotMeterProComfortWetNumber(coordinator),
            SwitchBotMeterProTemperatureOffsetNumber(coordinator),
            SwitchBotMeterProHumidityOffsetNumber(coordinator),
        ]
        if isinstance(coordinator.device, switchbot.SwitchbotMeterProCO2):
            entities.extend(
                [
                    SwitchBotMeterProCO2DisplayTimeOffsetNumber(coordinator),
                    USBIntervalNumber(coordinator),
                    SwitchBotMeterProCO2ThresholdGoodNumber(coordinator),
                    SwitchBotMeterProCO2ThresholdModerateNumber(coordinator),
                    SwitchBotMeterProCO2WeatherTemperatureNumber(coordinator),
                    SwitchBotMeterProCO2WeatherHumidityNumber(coordinator),
                ]
            )
        async_add_entities(entities)


class SwitchBotMeterProCO2DisplayTimeOffsetNumber(
    SwitchbotConnectionPolledEntity, NumberEntity
):
    """Number entity to set the time offset for Meter Pro CO2 devices."""

    _device: switchbot.SwitchbotMeterProCO2
    _attr_device_class = NumberDeviceClass.DURATION
    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "display_time_offset"
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = -_MAX_TIME_OFFSET_MINUTES
    _attr_native_max_value = _MAX_TIME_OFFSET_MINUTES
    _attr_native_step = 1.0
    _attr_native_unit_of_measurement = UnitOfTime.MINUTES
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator: SwitchbotDataUpdateCoordinator) -> None:
        """Initialize the number entity."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.base_unique_id}_display_time_offset"

    @exception_handler
    @override
    async def async_set_native_value(self, value: float) -> None:
        """Set the time offset."""
        _LOGGER.debug("Setting time offset to %s minutes for %s", value, self._address)
        offset_minutes = round(value)
        offset_seconds = offset_minutes * _SECONDS_IN_MINUTE
        await self._device.set_time_offset(offset_seconds)
        self._attr_native_value = offset_minutes
        self.async_write_ha_state()

    @override
    async def _async_read_value(self) -> None:
        """Fetch the latest time offset from the device."""
        offset_seconds = await self._device.get_time_offset()
        self._attr_native_value = round(offset_seconds / _SECONDS_IN_MINUTE)


class _ComfortLimitNumber(SwitchbotConnectionPolledEntity, NumberEntity):
    """Read and update a single field of the shared comfort profile."""

    field: str

    @exception_handler
    async def async_set_native_value(self, value: float) -> None:
        async with self.coordinator.display_lock:
            limits = await self._device.get_comfortlevel()
            if self.field in ("dry", "wet") and value != int(value):
                raise HomeAssistantError(translation_domain=DOMAIN, translation_key="humidity_step")
            limits[self.field] = int(value) if self.field in ("dry", "wet") else value
            await self._device.set_comfortlevel(**limits)
        self._attr_native_value = value
        self.async_write_ha_state()

    async def _async_read_value(self) -> None:
        limits = await self._device.get_comfortlevel()
        self._attr_native_value = limits[self.field]


class SwitchBotMeterProComfortColdNumber(_ComfortLimitNumber):
    """Comfort Cold temperature threshold."""

    field = "cold"
    _device: switchbot.SwitchbotMeterPro
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "comfort_cold"
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = -20.0
    _attr_native_max_value = 79.5
    _attr_native_step = 0.5
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS

    def __init__(self, coordinator: SwitchbotDataUpdateCoordinator) -> None:
        """Initialize comfort cold threshold number."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.base_unique_id}_comfort_cold"


class SwitchBotMeterProComfortHotNumber(_ComfortLimitNumber):
    """Comfort Hot temperature threshold."""

    field = "hot"
    _device: switchbot.SwitchbotMeterPro
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "comfort_hot"
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = -19.5
    _attr_native_max_value = 80.0
    _attr_native_step = 0.5
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS

    def __init__(self, coordinator: SwitchbotDataUpdateCoordinator) -> None:
        """Initialize comfort hot threshold number."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.base_unique_id}_comfort_hot"


class SwitchBotMeterProComfortDryNumber(_ComfortLimitNumber):
    """Comfort Dry relative humidity threshold."""

    field = "dry"
    _device: switchbot.SwitchbotMeterPro
    _attr_device_class = NumberDeviceClass.HUMIDITY
    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "comfort_dry"
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = 1
    _attr_native_max_value = 98
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE

    def __init__(self, coordinator: SwitchbotDataUpdateCoordinator) -> None:
        """Initialize comfort dry threshold number."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.base_unique_id}_comfort_dry"


class SwitchBotMeterProComfortWetNumber(_ComfortLimitNumber):
    """Comfort Wet relative humidity threshold."""

    field = "wet"
    _device: switchbot.SwitchbotMeterPro
    _attr_device_class = NumberDeviceClass.HUMIDITY
    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "comfort_wet"
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = 2
    _attr_native_max_value = 99
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE

    def __init__(self, coordinator: SwitchbotDataUpdateCoordinator) -> None:
        """Initialize comfort wet threshold number."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.base_unique_id}_comfort_wet"


class SwitchBotMeterProTemperatureOffsetNumber(
    SwitchbotConnectionPolledEntity, NumberEntity
):
    """Temperature calibration offset."""

    _device: switchbot.SwitchbotMeterPro
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "temperature_offset"
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = -10.0
    _attr_native_max_value = 10.0
    _attr_native_step = 0.1
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS

    def __init__(self, coordinator: SwitchbotDataUpdateCoordinator) -> None:
        """Initialize temperature offset number."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.base_unique_id}_temperature_offset"
        self._attr_native_value = 0.0

    @exception_handler
    @override
    async def async_set_native_value(self, value: float) -> None:
        """Set temperature offset."""
        async with self.coordinator.display_lock:
            offsets = await self._device.get_temperature_humidity_offsets()
            await self._device.set_temperature_humidity_offsets(
                temperature_offset=value, humidity_offset=offsets["humidity_offset"]
            )
        self._attr_native_value = value
        self.async_write_ha_state()

    @override
    async def _async_read_value(self) -> None:
        """Fetch calibration offsets."""
        offsets = await self._device.get_temperature_humidity_offsets()
        self._attr_native_value = offsets["temperature_offset"]


class SwitchBotMeterProHumidityOffsetNumber(
    SwitchbotConnectionPolledEntity, NumberEntity
):
    """Humidity calibration offset."""

    _device: switchbot.SwitchbotMeterPro
    _attr_device_class = NumberDeviceClass.HUMIDITY
    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "humidity_offset"
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = -30
    _attr_native_max_value = 30
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE

    def __init__(self, coordinator: SwitchbotDataUpdateCoordinator) -> None:
        """Initialize humidity offset number."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.base_unique_id}_humidity_offset"
        self._attr_native_value = 0

    @exception_handler
    @override
    async def async_set_native_value(self, value: float) -> None:
        """Set humidity offset."""
        async with self.coordinator.display_lock:
            offsets = await self._device.get_temperature_humidity_offsets()
            await self._device.set_temperature_humidity_offsets(
                humidity_offset=int(value), temperature_offset=offsets["temperature_offset"]
            )
        self._attr_native_value = int(value)
        self.async_write_ha_state()

    @override
    async def _async_read_value(self) -> None:
        """Fetch calibration offsets."""
        offsets = await self._device.get_temperature_humidity_offsets()
        self._attr_native_value = offsets["humidity_offset"]


class SwitchBotMeterProCO2ThresholdGoodNumber(
    SwitchbotConnectionPolledEntity, NumberEntity
):
    """CO2 Good Air Quality threshold (Green boundary)."""

    _device: switchbot.SwitchbotMeterProCO2
    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "co2_threshold_good"
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = 500
    _attr_native_max_value = 1800
    _attr_native_step = 100
    _attr_native_unit_of_measurement = PARTS_PER_MILLION

    def __init__(self, coordinator: SwitchbotDataUpdateCoordinator) -> None:
        """Initialize CO2 good threshold number."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.base_unique_id}_co2_threshold_good"

    @exception_handler
    @override
    async def async_set_native_value(self, value: float) -> None:
        """Set CO2 good threshold."""
        async with self.coordinator.display_lock:
            thresholds = await self._device.get_co2_thresholds()
            thresholds["lower"] = int(value)
            await self._device.set_co2_thresholds(**thresholds)
        self._attr_native_value = int(value)
        self.async_write_ha_state()

    @override
    async def _async_read_value(self) -> None:
        """Read the current boundary from the device."""
        self._attr_native_value = (await self._device.get_co2_thresholds())["lower"]


class SwitchBotMeterProCO2ThresholdModerateNumber(
    SwitchbotConnectionPolledEntity, NumberEntity
):
    """CO2 Moderate Air Quality threshold (Orange/Red boundary)."""

    _device: switchbot.SwitchbotMeterProCO2
    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "co2_threshold_moderate"
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = 600
    _attr_native_max_value = 1900
    _attr_native_step = 100
    _attr_native_unit_of_measurement = PARTS_PER_MILLION

    def __init__(self, coordinator: SwitchbotDataUpdateCoordinator) -> None:
        """Initialize CO2 moderate threshold number."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.base_unique_id}_co2_threshold_moderate"

    @exception_handler
    @override
    async def async_set_native_value(self, value: float) -> None:
        """Set CO2 moderate threshold."""
        async with self.coordinator.display_lock:
            thresholds = await self._device.get_co2_thresholds()
            thresholds["upper"] = int(value)
            await self._device.set_co2_thresholds(**thresholds)
        self._attr_native_value = int(value)
        self.async_write_ha_state()

    @override
    async def _async_read_value(self) -> None:
        """Read the current boundary from the device."""
        self._attr_native_value = (await self._device.get_co2_thresholds())["upper"]


class SwitchBotMeterProCO2WeatherTemperatureNumber(
    SwitchbotConnectionPolledEntity, NumberEntity
):
    """Outdoor (weather) temperature stored on Meter Pro CO2."""

    _device: switchbot.SwitchbotMeterProCO2
    _attr_device_class = NumberDeviceClass.TEMPERATURE
    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "weather_temperature"
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = -127.9
    _attr_native_max_value = 127.9
    _attr_native_step = 0.1
    _attr_native_unit_of_measurement = UnitOfTemperature.CELSIUS
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator: SwitchbotDataUpdateCoordinator) -> None:
        """Initialize the weather temperature number."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.base_unique_id}_weather_temperature"

    @exception_handler
    @override
    async def async_set_native_value(self, value: float) -> None:
        """Set the displayed outdoor temperature."""
        async with self.coordinator.display_lock:
            require_manual_weather(self.coordinator)
            await self._device.set_weather(temperature_c=value)
        self._attr_native_value = value
        self.async_write_ha_state()

    @override
    async def _async_read_value(self) -> None:
        """Fetch the displayed outdoor temperature."""
        weather = await self._device.get_weather()
        self._attr_native_value = weather["temperature_c"]


class SwitchBotMeterProCO2WeatherHumidityNumber(
    SwitchbotConnectionPolledEntity, NumberEntity
):
    """Outdoor (weather) humidity stored on Meter Pro CO2."""

    _device: switchbot.SwitchbotMeterProCO2
    _attr_device_class = NumberDeviceClass.HUMIDITY
    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "weather_humidity"
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = 1
    _attr_native_max_value = 99
    _attr_native_step = 1
    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_entity_registry_enabled_default = False

    def __init__(self, coordinator: SwitchbotDataUpdateCoordinator) -> None:
        """Initialize the weather humidity number."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.base_unique_id}_weather_humidity"

    @exception_handler
    @override
    async def async_set_native_value(self, value: float) -> None:
        """Set the displayed outdoor humidity."""
        async with self.coordinator.display_lock:
            require_manual_weather(self.coordinator)
            await self._device.set_weather(humidity=value)
        self._attr_native_value = int(value)
        self.async_write_ha_state()

    @override
    async def _async_read_value(self) -> None:
        """Fetch the displayed outdoor humidity."""
        weather = await self._device.get_weather()
        self._attr_native_value = weather["humidity"]

class USBIntervalNumber(SwitchbotConnectionPolledEntity, NumberEntity):
    """Measurement interval used while the CO2 meter is USB powered."""

    _attr_translation_key = "usb_interval_seconds"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_mode = NumberMode.BOX
    _attr_native_min_value = 1
    _attr_native_max_value = 65535
    _attr_native_step = 1
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS

    def __init__(self, coordinator):
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.base_unique_id}_usb_interval_seconds"

    async def _async_read_value(self):
        self._attr_native_value = await self._device.get_co2_update_interval_plugged()

    @exception_handler
    async def async_set_native_value(self, value):
        if not 1 <= value <= 65535 or value != int(value):
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="usb_interval_invalid")
        async with self.coordinator.display_lock:
            await self._device.set_co2_update_interval_plugged(int(value))
            await self._async_read_value()
        self.async_write_ha_state()
        if self._attr_native_value != value:
            raise HomeAssistantError(translation_domain=DOMAIN, translation_key="usb_interval_unconfirmed")
