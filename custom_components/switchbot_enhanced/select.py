# SPDX-License-Identifier: Apache-2.0
# Modified for SwitchBot Meter Pro Enhanced by Robin Erhardt and contributors.
# Based on the upstream Home Assistant SwitchBot integration and its forks; see NOTICE.

"""Select platform for SwitchBot Meter Pro."""

import contextlib
from datetime import timedelta
import logging
from typing import override

from custom_components.switchbot_enhanced._vendor import switchbot
from custom_components.switchbot_enhanced._vendor.switchbot import (
    MeterProDisplaySource,
    MeterProWeatherIcon,
)

from homeassistant.components.select import SelectEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .const import CONF_AUTO_DISPLAY_ICON, DEFAULT_AUTO_DISPLAY_ICON
from .coordinator import SwitchbotConfigEntry, SwitchbotDataUpdateCoordinator
from .entity import SwitchbotConnectionPolledEntity, exception_handler, sync_config_control_visibility
from .weather_sync import automatic_weather_enabled, require_manual_weather
from homeassistant.exceptions import HomeAssistantError

_LOGGER = logging.getLogger(__name__)
PARALLEL_UPDATES = 0

SCAN_INTERVAL = timedelta(days=7)
TIME_FORMAT_12H = "12h"
TIME_FORMAT_24H = "24h"
TIME_FORMAT_OPTIONS = [TIME_FORMAT_12H, TIME_FORMAT_24H]

DATE_FORMAT_MM_DD = "mm_dd"
DATE_FORMAT_DD_MM = "dd_mm"
DATE_FORMAT_OPTIONS = [DATE_FORMAT_MM_DD, DATE_FORMAT_DD_MM]

BUZZER_VOL_LOW = "low"
BUZZER_VOL_MEDIUM = "medium"
BUZZER_VOL_HIGH = "high"
BUZZER_VOLUME_OPTIONS = [BUZZER_VOL_LOW, BUZZER_VOL_MEDIUM, BUZZER_VOL_HIGH]

INTERVAL_5M = "5m"
INTERVAL_10M = "10m"
INTERVAL_30M = "30m"
CO2_INTERVAL_OPTIONS = [INTERVAL_5M, INTERVAL_10M, INTERVAL_30M]

WEATHER_ICON_OPTIONS = [
    "none",
    "sunny",
    "partly_cloudy",
    "cloudy",
    "rainy",
    "pouring",
    "snowy",
    "heavy_snow",
]
WEATHER_OPTION_TO_ICON: dict[str, MeterProWeatherIcon] = {
    "none": MeterProWeatherIcon.NONE,
    "sunny": MeterProWeatherIcon.SUNNY,
    "partly_cloudy": MeterProWeatherIcon.PARTLY_CLOUDY,
    "cloudy": MeterProWeatherIcon.CLOUDY,
    "rainy": MeterProWeatherIcon.RAINY,
    "pouring": MeterProWeatherIcon.POURING,
    "snowy": MeterProWeatherIcon.SNOWY,
    "heavy_snow": MeterProWeatherIcon.HEAVY_SNOW,
}
WEATHER_ICON_TO_OPTION: dict[MeterProWeatherIcon, str] = {
    icon: option for option, icon in WEATHER_OPTION_TO_ICON.items()
}
DISPLAY_SOURCE_OPTIONS = ["none", "sensor", "local_weather", "outdoor_meter"]
DISPLAY_SOURCE_TO_OPTION: dict[str, MeterProDisplaySource] = {
    "none": MeterProDisplaySource.NONE,
    "sensor": MeterProDisplaySource.SENSOR,
    "local_weather": MeterProDisplaySource.LOCAL_WEATHER,
    "outdoor_meter": MeterProDisplaySource.OUTDOOR_METER,
}
DISPLAY_SOURCE_FROM_OPTION = {
    value: key for key, value in DISPLAY_SOURCE_TO_OPTION.items()
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: SwitchbotConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up SwitchBot select platform."""
    coordinator = entry.runtime_data

    if isinstance(coordinator.device, switchbot.SwitchbotMeterPro):
        entities: list[SelectEntity] = [
            SwitchBotMeterProCO2TimeFormatSelect(coordinator),
            SwitchBotMeterProDateFormatSelect(coordinator),
            TopButtonModeSelect(coordinator),
            SwitchBotMeterProTemperatureUpdateIntervalSelect(coordinator),
            SwitchBotMeterProDisplaySourceSelect(coordinator),
        ]
        if isinstance(coordinator.device, switchbot.SwitchbotMeterProCO2):
            entities.extend(
                [
                    SwitchBotMeterProCO2BuzzerVolumeSelect(coordinator),
                    SwitchBotMeterProCO2UpdateIntervalSelect(coordinator),
                    SwitchBotMeterProWeatherConditionSelect(coordinator),
                ]
            )
        async_add_entities(entities)


class SwitchBotMeterProCO2TimeFormatSelect(
    SwitchbotConnectionPolledEntity, SelectEntity
):
    """Select entity to set time display format on Meter Pro CO2."""

    _device: switchbot.SwitchbotMeterProCO2
    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "time_format"
    _attr_options = TIME_FORMAT_OPTIONS

    def __init__(self, coordinator: SwitchbotDataUpdateCoordinator) -> None:
        """Initialize the select entity."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.base_unique_id}_time_format"

    @exception_handler
    @override
    async def async_select_option(self, option: str) -> None:
        """Change the time display format."""
        _LOGGER.debug("Setting time format to %s for %s", option, self._address)
        is_12h_mode = option == TIME_FORMAT_12H
        await self._device.set_time_display_format(is_12h_mode)
        self._attr_current_option = option
        self.async_write_ha_state()

    @override
    async def _async_read_value(self) -> None:
        """Fetch the latest time format from the device."""
        device_time = await self._device.get_datetime()
        self._attr_current_option = (
            TIME_FORMAT_12H if device_time["12h_mode"] else TIME_FORMAT_24H
        )


class SwitchBotMeterProDisplaySourceSelect(
    SwitchbotConnectionPolledEntity, SelectEntity
):
    """Select entity for the reliably readable second LCD profile source."""

    _device: switchbot.SwitchbotMeterPro
    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "display_source"
    _attr_options = DISPLAY_SOURCE_OPTIONS

    def __init__(self, coordinator: SwitchbotDataUpdateCoordinator) -> None:
        """Initialize the display source selector."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.base_unique_id}_display_source"
        if not isinstance(self._device, switchbot.SwitchbotMeterProCO2):
            self._attr_options = [o for o in DISPLAY_SOURCE_OPTIONS if o != "local_weather"]

    @exception_handler
    @override
    async def async_select_option(self, option: str) -> None:
        """Set profile 2's data source and apply its IN/OUT icon preference."""
        if option not in self.options:
            raise ValueError(f"Unsupported display source: {option}")
        async with self.coordinator.display_lock:
            settings = await self._device.get_device_settings()
            slots = settings.get("display_slots", [])
            if len(slots) < 2:
                raise ValueError("Unable to read display slot 2")
            current = slots[1]
            kwargs = {}
            if option == "outdoor_meter":
                if not (mac := settings.get("external_sensor_mac_2")):
                    raise ValueError("Pair an Outdoor Meter with slot 2 first")
                kwargs["mac_address"] = mac
            outdoor_source = option in ("outdoor_meter", "local_weather")
            outdoor_icon = bool(current.get("outdoor_icon", outdoor_source))
            if self.coordinator.config_entry.options.get(CONF_AUTO_DISPLAY_ICON, DEFAULT_AUTO_DISPLAY_ICON) and option != "none":
                outdoor_icon = outdoor_source
            await self._device.set_display_source(
                **kwargs,
                slot=2,
                source=DISPLAY_SOURCE_TO_OPTION[option],
                outdoor_icon=outdoor_icon,
            )
            await self.coordinator.forget_slot(2)
        self._attr_current_option = option
        self.async_write_ha_state()

    @override
    async def _async_read_value(self) -> None:
        """Read profile 2's source from the device settings response."""
        settings = await self._device.get_device_settings()
        slots = settings.get("display_slots", [])
        if len(slots) < 2:
            return
        source = slots[1].get("source")
        if isinstance(source, MeterProDisplaySource):
            self._attr_current_option = DISPLAY_SOURCE_FROM_OPTION.get(source)
        elif isinstance(source, int):
            try:
                self._attr_current_option = DISPLAY_SOURCE_FROM_OPTION.get(
                    MeterProDisplaySource(source)
                )
            except ValueError:
                self._attr_current_option = None


class SwitchBotMeterProDateFormatSelect(SwitchbotConnectionPolledEntity, SelectEntity):
    """Select entity to set date display format on Meter Pro."""

    _device: switchbot.SwitchbotMeterPro
    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "date_format"
    _attr_options = DATE_FORMAT_OPTIONS

    def __init__(self, coordinator: SwitchbotDataUpdateCoordinator) -> None:
        """Initialize the select entity."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.base_unique_id}_date_format"

    @exception_handler
    @override
    async def async_select_option(self, option: str) -> None:
        """Change the date display format."""
        is_month_first = option == DATE_FORMAT_MM_DD
        async with self.coordinator.display_lock:
            await self._device.set_date_display_format(is_month_first)
            await self._async_read_value()
        self.async_write_ha_state()
        if self._attr_current_option != option:
            raise HomeAssistantError(f"Meter reported {self._attr_current_option} after requesting {option}")

    @override
    async def _async_read_value(self) -> None:
        """Read the configured date format when reported by the firmware."""
        settings = await self._device.get_device_settings()
        self._attr_current_option = {True: DATE_FORMAT_MM_DD, False: DATE_FORMAT_DD_MM}.get(
            settings.get("month_first")
        )


class SwitchBotMeterProCO2BuzzerVolumeSelect(
    SwitchbotConnectionPolledEntity, SelectEntity
):
    """Select entity to set buzzer volume on Meter Pro CO2."""

    _device: switchbot.SwitchbotMeterProCO2
    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "buzzer_volume"
    _attr_options = BUZZER_VOLUME_OPTIONS

    def __init__(self, coordinator: SwitchbotDataUpdateCoordinator) -> None:
        """Initialize the select entity."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.base_unique_id}_buzzer_volume"

    @exception_handler
    @override
    async def async_select_option(self, option: str) -> None:
        """Change the buzzer volume."""
        vol_map = {BUZZER_VOL_LOW: 2, BUZZER_VOL_MEDIUM: 3, BUZZER_VOL_HIGH: 4}
        async with self.coordinator.display_lock:
            sound = await self._device.get_alert_sound()
            await self._device.set_alert_sound(sound_on=sound["sound_on"], volume=vol_map[option])
        self._attr_current_option = option
        self.async_write_ha_state()

    @override
    async def _async_read_value(self) -> None:
        """Read the configured buzzer volume."""
        sound = await self._device.get_alert_sound()
        self._attr_current_option = {2: BUZZER_VOL_LOW, 3: BUZZER_VOL_MEDIUM, 4: BUZZER_VOL_HIGH}.get(sound["volume"])


class SwitchBotMeterProCO2UpdateIntervalSelect(
    SwitchbotConnectionPolledEntity, SelectEntity
):
    """Select entity to set CO2 update interval on Meter Pro CO2."""

    _device: switchbot.SwitchbotMeterProCO2
    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "co2_update_interval"
    _attr_options = CO2_INTERVAL_OPTIONS

    def __init__(self, coordinator: SwitchbotDataUpdateCoordinator) -> None:
        """Initialize the select entity."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.base_unique_id}_co2_update_interval"

    @exception_handler
    @override
    async def async_select_option(self, option: str) -> None:
        """Change the CO2 measurement update interval."""
        sec_map = {INTERVAL_5M: 300, INTERVAL_10M: 600, INTERVAL_30M: 1800}
        await self._device.set_co2_update_interval(sec_map[option])
        self._attr_current_option = option
        self.async_write_ha_state()

    @override
    async def _async_read_value(self) -> None:
        """Fetch active CO2 update interval."""
        sec = await self._device.get_co2_update_interval()
        if sec == 300:
            self._attr_current_option = INTERVAL_5M
        elif sec == 600:
            self._attr_current_option = INTERVAL_10M
        elif sec == 1800:
            self._attr_current_option = INTERVAL_30M


class SwitchBotMeterProTemperatureUpdateIntervalSelect(
    SwitchbotConnectionPolledEntity, SelectEntity
):
    """Select entity to set temperature and humidity update interval on Meter Pro."""

    _device: switchbot.SwitchbotMeterPro
    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "temperature_update_interval"
    _attr_options = CO2_INTERVAL_OPTIONS

    def __init__(self, coordinator: SwitchbotDataUpdateCoordinator) -> None:
        """Initialize the select entity."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.base_unique_id}_temperature_update_interval"

    @exception_handler
    @override
    async def async_select_option(self, option: str) -> None:
        """Change the temperature measurement update interval."""
        sec_map = {INTERVAL_5M: 300, INTERVAL_10M: 600, INTERVAL_30M: 1800}
        await self._device.set_temperature_update_interval(sec_map[option])
        self._attr_current_option = option
        self.async_write_ha_state()

    @override
    async def _async_read_value(self) -> None:
        """Fetch active temperature update interval."""
        sec = await self._device.get_temperature_update_interval()
        if sec == 300:
            self._attr_current_option = INTERVAL_5M
        elif sec == 600:
            self._attr_current_option = INTERVAL_10M
        elif sec == 1800:
            self._attr_current_option = INTERVAL_30M


class SwitchBotMeterProWeatherConditionSelect(
    SwitchbotConnectionPolledEntity, SelectEntity
):
    """Select entity to set weather condition icon on Meter Pro."""

    _device: switchbot.SwitchbotMeterProCO2
    _attr_entity_category = EntityCategory.CONFIG
    _attr_translation_key = "weather_condition"
    _attr_options = WEATHER_ICON_OPTIONS

    def __init__(self, coordinator: SwitchbotDataUpdateCoordinator) -> None:
        """Initialize the weather condition select entity."""
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.base_unique_id}_weather_condition"
        self._attr_entity_registry_visible_default = not automatic_weather_enabled(coordinator)
        if not self._attr_entity_registry_visible_default:
            self._attr_options = ["automatic"]
            self._attr_current_option = "automatic"

    async def async_added_to_hass(self) -> None:
        await super().async_added_to_hass()
        sync_config_control_visibility(self, self.entity_registry_visible_default)

    @exception_handler
    @override
    async def async_select_option(self, option: str) -> None:
        """Change the displayed weather condition icon."""
        if option == "automatic" and automatic_weather_enabled(self.coordinator):
            return
        async with self.coordinator.display_lock:
            require_manual_weather(self.coordinator)
            await self._device.set_weather(icon=WEATHER_OPTION_TO_ICON[option])
        self._attr_current_option = option
        self.async_write_ha_state()

    @override
    async def _async_read_value(self) -> None:
        """Fetch active weather condition icon."""
        if automatic_weather_enabled(self.coordinator):
            return
        weather = await self._device.get_weather()
        self._attr_current_option = None
        if (icon := weather.get("icon")) is not None:
            with contextlib.suppress(ValueError):
                self._attr_current_option = WEATHER_ICON_TO_OPTION.get(MeterProWeatherIcon(icon))


class TopButtonModeSelect(SwitchbotConnectionPolledEntity, SelectEntity):
    _attr_translation_key = "top_button_mode"
    _attr_entity_category = EntityCategory.CONFIG
    _attr_options = ["refresh", "unit", "source"]

    def __init__(self, coordinator):
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.base_unique_id}_top_button_mode"

    def _apply_button_settings(self, settings):
        self._attr_current_option = {(False, False): "refresh", (True, False): "unit",
                                     (False, True): "source"}.get((settings["change_unit"], settings["change_data_source"]))

    @exception_handler
    async def async_select_option(self, option):
        if option not in self.options:
            raise ValueError("Unknown top button function")
        async with self.coordinator.display_lock:
            await self._device.set_button_function(
                change_unit=option == "unit", change_data_source=option == "source"
            )
            self._apply_button_settings(await self._device.get_button_function())
        self.async_write_ha_state()

    async def _async_read_value(self):
        async with self.coordinator.display_lock:
            self._apply_button_settings(await self._device.get_button_function())
