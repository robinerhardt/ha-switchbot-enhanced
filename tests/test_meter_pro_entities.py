"""Unit tests for SwitchBot Meter Pro and Meter Pro CO2 custom entities."""

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch
import pytest

from custom_components.switchbot_enhanced._vendor.switchbot import SwitchbotModel

from homeassistant.exceptions import ServiceValidationError
from custom_components.switchbot_enhanced.binary_sensor import (
    SwitchBotMeterProCO2PowerBinarySensor,
    async_setup_entry as async_setup_binary_sensor,
)
from custom_components.switchbot_enhanced.button import (
    SwitchBotMeterProCO2CalibrateButton,
    SwitchBotMeterProCO2ForceMeasurementButton,
    SwitchBotMeterProCO2SilenceAlarmButton,
    SwitchBotMeterProRefreshButton,
    SwitchBotMeterProSyncDateTimeButton,
    async_setup_entry as async_setup_button,
)
from custom_components.switchbot_enhanced.number import (
    SwitchBotMeterProCO2DisplayTimeOffsetNumber,
    SwitchBotMeterProCO2ThresholdGoodNumber,
    SwitchBotMeterProCO2ThresholdModerateNumber,
    SwitchBotMeterProCO2WeatherHumidityNumber,
    SwitchBotMeterProCO2WeatherTemperatureNumber,
    SwitchBotMeterProComfortColdNumber,
    SwitchBotMeterProComfortDryNumber,
    SwitchBotMeterProComfortHotNumber,
    SwitchBotMeterProComfortWetNumber,
    SwitchBotMeterProHumidityOffsetNumber,
    SwitchBotMeterProTemperatureOffsetNumber,
    async_setup_entry as async_setup_number,
)
from custom_components.switchbot_enhanced.select import (
    SwitchBotMeterProCO2BuzzerVolumeSelect,
    SwitchBotMeterProCO2TimeFormatSelect,
    SwitchBotMeterProCO2UpdateIntervalSelect,
    SwitchBotMeterProDateFormatSelect,
    SwitchBotMeterProDisplaySourceSelect,
    SwitchBotMeterProTemperatureUpdateIntervalSelect,
    SwitchBotMeterProWeatherConditionSelect,
    async_setup_entry as async_setup_select,
)
from custom_components.switchbot_enhanced.sensor import (
    SwitchBotMeterProFirmwareSensor,
    async_setup_entry as async_setup_sensor,
)
from custom_components.switchbot_enhanced.services import (
    ICON_MAP,
    async_meter_pro_set_external_sensor_mac,
    async_meter_pro_set_weather,
)
from custom_components.switchbot_enhanced.switch import (
    SwitchBotMeterProBatteryIndicatorSwitch,
    SwitchBotMeterProCO2BuzzerSoundSwitch,
    SwitchBotMeterProDisplayDataSourceSwitch,
    async_setup_entry as async_setup_switch,
)


# =========================================================================
# Switch Platform Tests
# =========================================================================

async def test_battery_indicator_switch(mock_meter_pro_coordinator):
    """Test battery indicator toggle switch."""
    entity = SwitchBotMeterProBatteryIndicatorSwitch(mock_meter_pro_coordinator)
    assert entity.unique_id == "aa:bb:cc:dd:ee:ff-battery_indicator"
    assert entity.translation_key == "battery_indicator"

    with patch.object(entity, "async_write_ha_state"):
        await entity.async_turn_off()
        mock_meter_pro_coordinator.device.show_battery_level.assert_awaited_once_with(False)
        assert entity.is_on is False

        await entity.async_turn_on()
        mock_meter_pro_coordinator.device.show_battery_level.assert_awaited_with(True)
        assert entity.is_on is True


async def test_buzzer_sound_switch(mock_meter_pro_co2_coordinator):
    """Test buzzer audible alarm switch."""
    entity = SwitchBotMeterProCO2BuzzerSoundSwitch(mock_meter_pro_co2_coordinator)
    assert entity.unique_id == "aa:bb:cc:dd:ee:ff-buzzer_sound"
    assert entity.translation_key == "buzzer_sound"

    with patch.object(entity, "async_write_ha_state"):
        await entity.async_turn_off()
        mock_meter_pro_co2_coordinator.device.set_alert_sound.assert_awaited_once_with(
            sound_on=False, volume=3
        )
        assert entity.is_on is False

        await entity.async_turn_on()
        mock_meter_pro_co2_coordinator.device.set_alert_sound.assert_awaited_with(
            sound_on=True, volume=3
        )
        assert entity.is_on is True

    await entity._async_read_value()
    mock_meter_pro_co2_coordinator.device.get_alert_sound.assert_awaited()
    assert entity.is_on is True


async def test_display_data_source_switch(mock_meter_pro_coordinator):
    """Test in/out sensor toggle switch."""
    entity = SwitchBotMeterProDisplayDataSourceSwitch(mock_meter_pro_coordinator)
    assert entity.unique_id == "aa:bb:cc:dd:ee:ff-display_data_source"
    assert entity.translation_key == "display_data_source"
    assert entity.is_on is False

    mock_meter_pro_coordinator.device.get_display_data_source = AsyncMock(return_value=True)
    await entity._async_read_value()
    assert entity.is_on is True

    mock_meter_pro_coordinator.device.get_display_data_source.return_value = False
    await entity._async_read_value()
    assert entity.is_on is False

    with patch.object(entity, "async_write_ha_state"):
        await entity.async_turn_on()
        mock_meter_pro_coordinator.device.set_display_data_source.assert_awaited_once_with(
            outdoor=True
        )
        assert entity.is_on is True

        await entity.async_turn_off()
        mock_meter_pro_coordinator.device.set_display_data_source.assert_awaited_with(
            outdoor=False
        )
        assert entity.is_on is False


async def test_switch_setup_entry(mock_meter_pro_coordinator, mock_meter_pro_co2_coordinator):
    """Test async_setup_entry for switch platform."""
    added_entities = []
    callback = lambda entities: added_entities.extend(entities)

    # Meter Pro (non-CO2): should add battery indicator, display data source
    entry = MagicMock(runtime_data=mock_meter_pro_coordinator)
    await async_setup_switch(MagicMock(), entry, callback)
    assert any(isinstance(e, SwitchBotMeterProBatteryIndicatorSwitch) for e in added_entities)
    assert any(isinstance(e, SwitchBotMeterProDisplayDataSourceSwitch) for e in added_entities)
    assert not any(isinstance(e, SwitchBotMeterProCO2BuzzerSoundSwitch) for e in added_entities)

    # Meter Pro CO2: should add battery indicator, display data source, and buzzer sound
    added_entities.clear()
    entry = MagicMock(runtime_data=mock_meter_pro_co2_coordinator)
    await async_setup_switch(MagicMock(), entry, callback)
    assert any(isinstance(e, SwitchBotMeterProBatteryIndicatorSwitch) for e in added_entities)
    assert any(isinstance(e, SwitchBotMeterProDisplayDataSourceSwitch) for e in added_entities)
    assert any(isinstance(e, SwitchBotMeterProCO2BuzzerSoundSwitch) for e in added_entities)


# =========================================================================
# Select Platform Tests
# =========================================================================

async def test_time_format_select(mock_meter_pro_co2_coordinator):
    """Test time format select entity."""
    entity = SwitchBotMeterProCO2TimeFormatSelect(mock_meter_pro_co2_coordinator)
    assert entity.options == ["12h", "24h"]

    await entity._async_read_value()
    assert entity.current_option == "24h"

    with patch.object(entity, "async_write_ha_state"):
        await entity.async_select_option("12h")
        mock_meter_pro_co2_coordinator.device.set_time_display_format.assert_awaited_once_with(True)
        assert entity.current_option == "12h"

        await entity.async_select_option("24h")
        mock_meter_pro_co2_coordinator.device.set_time_display_format.assert_awaited_with(False)
        assert entity.current_option == "24h"


async def test_date_format_select(mock_meter_pro_coordinator):
    """Test date format select entity."""
    entity = SwitchBotMeterProDateFormatSelect(mock_meter_pro_coordinator)
    assert entity.options == ["mm_dd", "dd_mm"]

    with patch.object(entity, "async_write_ha_state"):
        mock_meter_pro_coordinator.device.get_device_settings.return_value = {"month_first": False}
        await entity.async_select_option("dd_mm")
        mock_meter_pro_coordinator.device.set_date_display_format.assert_awaited_once_with(False)
        assert entity.current_option == "dd_mm"

        mock_meter_pro_coordinator.device.get_device_settings.return_value = {"month_first": True}
        await entity.async_select_option("mm_dd")
        mock_meter_pro_coordinator.device.set_date_display_format.assert_awaited_with(True)
        assert entity.current_option == "mm_dd"


@pytest.mark.parametrize(("option", "unit", "source"), [
    ("refresh", False, False), ("unit", True, False), ("source", False, True),
])
async def test_top_button_mode(mock_meter_pro_coordinator, option, unit, source):
    from custom_components.switchbot_enhanced.select import TopButtonModeSelect

    coord = mock_meter_pro_coordinator
    device = coord.device
    device.get_button_function.return_value = {"change_unit": unit, "change_data_source": source}
    entity = TopButtonModeSelect(coord)
    with patch.object(entity, "async_write_ha_state"):
        await entity.async_select_option(option)
    device.set_button_function.assert_awaited_once_with(change_unit=unit, change_data_source=source)
    assert entity.current_option == option


async def test_buzzer_volume_select(mock_meter_pro_co2_coordinator):
    """Test buzzer volume select entity."""
    entity = SwitchBotMeterProCO2BuzzerVolumeSelect(mock_meter_pro_co2_coordinator)
    assert entity.options == ["low", "medium", "high"]

    with patch.object(entity, "async_write_ha_state"):
        await entity.async_select_option("high")
        mock_meter_pro_co2_coordinator.device.set_alert_sound.assert_awaited_once_with(
            sound_on=True, volume=4
        )
        assert entity.current_option == "high"


async def test_co2_update_interval_select(mock_meter_pro_co2_coordinator):
    """Test CO2 update interval select entity."""
    entity = SwitchBotMeterProCO2UpdateIntervalSelect(mock_meter_pro_co2_coordinator)
    assert entity.options == ["5m", "10m", "30m"]

    with patch.object(entity, "async_write_ha_state"):
        await entity.async_select_option("5m")
        mock_meter_pro_co2_coordinator.device.set_co2_update_interval.assert_awaited_once_with(300)
        assert entity.current_option == "5m"


async def test_temperature_update_interval_select(mock_meter_pro_coordinator):
    """Test temperature update interval select entity."""
    entity = SwitchBotMeterProTemperatureUpdateIntervalSelect(mock_meter_pro_coordinator)
    assert entity.options == ["5m", "10m", "30m"]

    with patch.object(entity, "async_write_ha_state"):
        await entity.async_select_option("10m")
        mock_meter_pro_coordinator.device.set_temperature_update_interval.assert_awaited_once_with(600)
        assert entity.current_option == "10m"


async def test_weather_condition_select(mock_meter_pro_co2_coordinator):
    """Test weather condition select entity."""
    entity = SwitchBotMeterProWeatherConditionSelect(mock_meter_pro_co2_coordinator)
    assert "sunny" in entity.options
    assert "heavy_snow" in entity.options
    assert "pouring" in entity.options
    assert entity.entity_registry_visible_default is True

    from custom_components.switchbot_enhanced._vendor.switchbot import MeterProWeatherIcon
    mock_meter_pro_co2_coordinator.device.get_weather = AsyncMock(
        return_value={"icon": MeterProWeatherIcon.SUNNY}
    )
    await entity._async_read_value()
    assert entity.current_option == "sunny"

    with patch.object(entity, "async_write_ha_state"):
        await entity.async_select_option("pouring")
        mock_meter_pro_co2_coordinator.device.set_weather.assert_awaited_once_with(
            icon=MeterProWeatherIcon.POURING
        )
        assert entity.current_option == "pouring"


async def test_display_source_select_reads_and_sets_profile_two(mock_meter_pro_coordinator):
    """The display source select reads the decoded profile and preserves its icon."""
    from custom_components.switchbot_enhanced._vendor.switchbot import MeterProDisplaySource

    mock_meter_pro_coordinator.config_entry.options = {"auto_display_icon": False}
    entity = SwitchBotMeterProDisplaySourceSelect(mock_meter_pro_coordinator)
    await entity._async_read_value()
    assert entity.current_option == "local_weather"

    with patch.object(entity, "async_write_ha_state"):
        await entity.async_select_option("sensor")
    mock_meter_pro_coordinator.device.set_display_source.assert_awaited_once_with(
        slot=2, source=MeterProDisplaySource.SENSOR, outdoor_icon=True
    )


async def test_weather_temperature_humidity_numbers(mock_meter_pro_co2_coordinator):
    """Test weather temperature and humidity number entities."""
    device = mock_meter_pro_co2_coordinator.device
    device.get_weather = AsyncMock(
        return_value={"temperature_c": -2.4, "humidity": 91}
    )
    temperature = SwitchBotMeterProCO2WeatherTemperatureNumber(
        mock_meter_pro_co2_coordinator
    )
    humidity = SwitchBotMeterProCO2WeatherHumidityNumber(
        mock_meter_pro_co2_coordinator
    )

    await temperature._async_read_value()
    await humidity._async_read_value()
    assert temperature.native_value == -2.4
    assert humidity.native_value == 91

    with patch.object(temperature, "async_write_ha_state"):
        await temperature.async_set_native_value(12.3)
    device.set_weather.assert_awaited_once_with(temperature_c=12.3)
    assert temperature.native_value == 12.3

    device.set_weather.reset_mock()
    with patch.object(humidity, "async_write_ha_state"):
        await humidity.async_set_native_value(55.0)
    device.set_weather.assert_awaited_once_with(humidity=55.0)
    assert humidity.native_value == 55


async def test_select_setup_entry(mock_meter_pro_coordinator, mock_meter_pro_co2_coordinator):
    """Test async_setup_entry for select platform."""
    added_entities = []
    callback = lambda entities: added_entities.extend(entities)

    entry = MagicMock(runtime_data=mock_meter_pro_co2_coordinator)
    await async_setup_select(None, entry, callback)
    types = [type(e) for e in added_entities]
    assert SwitchBotMeterProCO2TimeFormatSelect in types
    assert SwitchBotMeterProDateFormatSelect in types
    assert SwitchBotMeterProTemperatureUpdateIntervalSelect in types
    assert SwitchBotMeterProWeatherConditionSelect in types
    assert SwitchBotMeterProCO2BuzzerVolumeSelect in types
    assert SwitchBotMeterProCO2UpdateIntervalSelect in types


async def test_regular_meter_pro_has_no_weather_select(mock_meter_pro_coordinator):
    """The regular Meter Pro must not expose unsupported weather methods."""
    added_entities = []
    entry = MagicMock(runtime_data=mock_meter_pro_coordinator)
    await async_setup_select(None, entry, added_entities.extend)

    assert not any(isinstance(e, SwitchBotMeterProWeatherConditionSelect) for e in added_entities)


# =========================================================================
# Number Platform Tests
# =========================================================================

async def test_comfort_range_numbers(mock_meter_pro_coordinator):
    """Test comfort temperature and humidity threshold numbers."""
    cold = SwitchBotMeterProComfortColdNumber(mock_meter_pro_coordinator)
    hot = SwitchBotMeterProComfortHotNumber(mock_meter_pro_coordinator)
    dry = SwitchBotMeterProComfortDryNumber(mock_meter_pro_coordinator)
    wet = SwitchBotMeterProComfortWetNumber(mock_meter_pro_coordinator)

    # Read value
    await cold._async_read_value()
    assert cold.native_value == 20.0
    await hot._async_read_value()
    assert hot.native_value == 26.0
    await dry._async_read_value()
    assert dry.native_value == 40
    await wet._async_read_value()
    assert wet.native_value == 60

    # Write value
    with patch.object(cold, "async_write_ha_state"):
        await cold.async_set_native_value(19.5)
        mock_meter_pro_coordinator.device.set_comfortlevel.assert_awaited_once_with(
            cold=19.5,
            hot=26.0,
            dry=40,
            wet=60,
        )


async def test_calibration_offset_numbers(mock_meter_pro_coordinator):
    """Test temperature and humidity calibration offset numbers."""
    t_offset = SwitchBotMeterProTemperatureOffsetNumber(mock_meter_pro_coordinator)
    h_offset = SwitchBotMeterProHumidityOffsetNumber(mock_meter_pro_coordinator)

    await t_offset._async_read_value()
    assert t_offset.native_value == 0.0
    await h_offset._async_read_value()
    assert h_offset.native_value == 0

    with patch.object(t_offset, "async_write_ha_state"):
        await t_offset.async_set_native_value(1.2)
        mock_meter_pro_coordinator.device.set_temperature_humidity_offsets.assert_awaited_once_with(
            temperature_offset=1.2,
            humidity_offset=0,
        )


async def test_co2_threshold_numbers(mock_meter_pro_co2_coordinator):
    """Test CO2 air quality target range numbers."""
    good = SwitchBotMeterProCO2ThresholdGoodNumber(mock_meter_pro_co2_coordinator)
    moderate = SwitchBotMeterProCO2ThresholdModerateNumber(mock_meter_pro_co2_coordinator)

    await good._async_read_value()
    assert good.native_value == 900
    await moderate._async_read_value()
    assert moderate.native_value == 1600

    with patch.object(good, "async_write_ha_state"):
        await good.async_set_native_value(800)
        mock_meter_pro_co2_coordinator.device.set_co2_thresholds.assert_awaited_once_with(
            lower=800,
            upper=1600,
        )


async def test_display_time_offset_number(mock_meter_pro_co2_coordinator):
    """Test display time offset number."""
    offset_num = SwitchBotMeterProCO2DisplayTimeOffsetNumber(mock_meter_pro_co2_coordinator)
    await offset_num._async_read_value()
    assert offset_num.native_value == 5  # 300 seconds / 60 = 5 minutes

    with patch.object(offset_num, "async_write_ha_state"):
        await offset_num.async_set_native_value(10)
        mock_meter_pro_co2_coordinator.device.set_time_offset.assert_awaited_once_with(600)
        assert offset_num.native_value == 10


async def test_number_setup_entry(mock_meter_pro_coordinator, mock_meter_pro_co2_coordinator):
    """Test async_setup_entry for number platform."""
    added_entities = []
    callback = lambda entities: added_entities.extend(entities)

    entry = MagicMock(runtime_data=mock_meter_pro_co2_coordinator)
    await async_setup_number(None, entry, callback)
    types = [type(e) for e in added_entities]
    assert SwitchBotMeterProComfortColdNumber in types
    assert SwitchBotMeterProComfortHotNumber in types
    assert SwitchBotMeterProComfortDryNumber in types
    assert SwitchBotMeterProComfortWetNumber in types
    assert SwitchBotMeterProTemperatureOffsetNumber in types
    assert SwitchBotMeterProHumidityOffsetNumber in types
    assert SwitchBotMeterProCO2ThresholdGoodNumber in types
    assert SwitchBotMeterProCO2ThresholdModerateNumber in types
    assert SwitchBotMeterProCO2DisplayTimeOffsetNumber in types
    assert SwitchBotMeterProCO2WeatherTemperatureNumber in types
    assert SwitchBotMeterProCO2WeatherHumidityNumber in types


# =========================================================================
# Button Platform Tests
# =========================================================================

async def test_meter_pro_buttons(mock_meter_pro_co2_coordinator):
    """Test Meter Pro button entities."""
    sync_btn = SwitchBotMeterProSyncDateTimeButton(mock_meter_pro_co2_coordinator)
    refresh_btn = SwitchBotMeterProRefreshButton(mock_meter_pro_co2_coordinator)
    force_btn = SwitchBotMeterProCO2ForceMeasurementButton(mock_meter_pro_co2_coordinator)
    calib_btn = SwitchBotMeterProCO2CalibrateButton(mock_meter_pro_co2_coordinator)
    silence_btn = SwitchBotMeterProCO2SilenceAlarmButton(mock_meter_pro_co2_coordinator)

    await sync_btn.async_press()
    mock_meter_pro_co2_coordinator.device.set_datetime.assert_awaited_once()

    await refresh_btn.async_press()
    mock_meter_pro_co2_coordinator.device.refresh_measurements.assert_awaited_once()

    mock_meter_pro_co2_coordinator.device.force_new_co2_measurement.return_value = 550
    await force_btn.async_press()
    mock_meter_pro_co2_coordinator.device.force_new_co2_measurement.assert_awaited_once_with(readback=True)

    await calib_btn.async_press()
    mock_meter_pro_co2_coordinator.device.calibrate_co2_sensor.assert_awaited_once()

    await silence_btn.async_press()
    mock_meter_pro_co2_coordinator.device.silence_alarm.assert_awaited_once()


async def test_button_setup_entry(mock_meter_pro_coordinator, mock_meter_pro_co2_coordinator):
    """Test async_setup_entry for button platform."""
    added_entities = []
    callback = lambda entities: added_entities.extend(entities)

    # Meter Pro: sync clock + refresh
    entry = MagicMock(runtime_data=mock_meter_pro_coordinator)
    await async_setup_button(None, entry, callback)
    assert any(isinstance(e, SwitchBotMeterProSyncDateTimeButton) for e in added_entities)
    assert any(isinstance(e, SwitchBotMeterProRefreshButton) for e in added_entities)
    assert not any(isinstance(e, SwitchBotMeterProCO2ForceMeasurementButton) for e in added_entities)

    # Meter Pro CO2: sync clock + refresh + force CO2 + calibrate CO2 + silence alarm
    added_entities.clear()
    entry = MagicMock(runtime_data=mock_meter_pro_co2_coordinator)
    await async_setup_button(None, entry, callback)
    assert any(isinstance(e, SwitchBotMeterProSyncDateTimeButton) for e in added_entities)
    assert any(isinstance(e, SwitchBotMeterProRefreshButton) for e in added_entities)
    assert any(isinstance(e, SwitchBotMeterProCO2ForceMeasurementButton) for e in added_entities)
    assert any(isinstance(e, SwitchBotMeterProCO2CalibrateButton) for e in added_entities)
    assert any(isinstance(e, SwitchBotMeterProCO2SilenceAlarmButton) for e in added_entities)


# =========================================================================
# Services Tests
# =========================================================================

async def test_meter_pro_set_weather_service(mock_meter_pro_co2_coordinator):
    """Test meter_pro_set_weather service call."""
    call = MagicMock()
    call.data = {
        "device_id": "test_device_id",
        "icon": "sunny",
    }
    call.hass = MagicMock()

    mock_entry = MagicMock(runtime_data=mock_meter_pro_co2_coordinator)
    with patch(
        "custom_components.switchbot_enhanced.services._async_get_switchbot_entry_for_device_id",
        return_value=mock_entry,
    ), patch("custom_components.switchbot_enhanced.services.bluetooth.async_ble_device_from_address"):
        await async_meter_pro_set_weather(call)
        mock_meter_pro_co2_coordinator.device.set_weather.assert_awaited_once_with(
            icon=1, temperature_c=None, humidity=None
        )


async def test_meter_pro_set_weather_service_temperature_humidity(
    mock_meter_pro_co2_coordinator,
):
    """Test meter_pro_set_weather passes temperature and humidity without an icon."""
    call = MagicMock()
    call.data = {
        "device_id": "test_device_id",
        "temperature": -3.5,
        "humidity": 87.0,
    }
    call.hass = MagicMock()

    mock_entry = MagicMock(runtime_data=mock_meter_pro_co2_coordinator)
    with patch(
        "custom_components.switchbot_enhanced.services._async_get_switchbot_entry_for_device_id",
        return_value=mock_entry,
    ), patch("custom_components.switchbot_enhanced.services.bluetooth.async_ble_device_from_address"):
        await async_meter_pro_set_weather(call)
        mock_meter_pro_co2_coordinator.device.set_weather.assert_awaited_once_with(
            icon=None, temperature_c=-3.5, humidity=87.0
        )


async def test_meter_pro_set_weather_service_invalid_device():
    """Test meter_pro_set_weather rejects devices without CO2 weather support."""
    call = MagicMock()
    call.data = {
        "device_id": "test_device_id",
        "icon": "rainy",
    }
    call.hass = MagicMock()

    non_meter_pro = MagicMock()  # Not a supported Switchbot device
    mock_coord = MagicMock(device=non_meter_pro)
    mock_entry = MagicMock(runtime_data=mock_coord)

    with patch(
        "custom_components.switchbot_enhanced.services._async_get_switchbot_entry_for_device_id",
        return_value=mock_entry,
    ):
        with pytest.raises(ServiceValidationError):
            await async_meter_pro_set_weather(call)


async def test_meter_pro_set_weather_service_rejects_regular_meter(
    mock_meter_pro_coordinator,
):
    """Regular Meter Pro has no get_weather/set_weather library methods."""
    call = MagicMock()
    call.data = {"device_id": "test_device_id", "icon": "sunny"}
    call.hass = MagicMock()
    mock_entry = MagicMock(runtime_data=mock_meter_pro_coordinator)

    with patch(
        "custom_components.switchbot_enhanced.services._async_get_switchbot_entry_for_device_id",
        return_value=mock_entry,
    ):
        with pytest.raises(ServiceValidationError):
            await async_meter_pro_set_weather(call)
    mock_meter_pro_coordinator.device.set_weather.assert_not_called()


async def test_meter_pro_weather_icon_mappings():
    """Verify all weather icon mappings, especially the snow/rain fixes."""
    assert ICON_MAP["heavy_snow"] == 7
    assert ICON_MAP["light_snow"] == 6
    assert ICON_MAP["snowy"] == 6
    assert ICON_MAP["pouring"] == 5
    assert ICON_MAP["heavy_rain"] == 5
    assert ICON_MAP["rainy"] == 4
    assert ICON_MAP["cloudy"] == 3
    assert ICON_MAP["partly_cloudy"] == 2
    assert ICON_MAP["sunny"] == 1
    assert ICON_MAP["none"] == 0


async def test_meter_pro_set_external_sensor_mac_service(mock_meter_pro_coordinator):
    """Test meter_pro_set_external_sensor_mac service call."""
    call = MagicMock()
    call.data = {
        "device_id": "test_device_id",
        "mac_address": "AA:BB:CC:DD:EE:FF",
        "slot": 1,
    }
    call.hass = MagicMock()

    mock_entry = MagicMock(runtime_data=mock_meter_pro_coordinator)
    with patch(
        "custom_components.switchbot_enhanced.services._async_get_switchbot_entry_for_device_id",
        return_value=mock_entry,
    ):
        await async_meter_pro_set_external_sensor_mac(call)
        mock_meter_pro_coordinator.device.set_external_sensor_mac.assert_awaited_once_with(
            mac_address="AA:BB:CC:DD:EE:FF",
            slot=1,
            switch_display=True,
        )

        # Test with explicit switch_display=False
        mock_meter_pro_coordinator.device.set_external_sensor_mac.reset_mock()
        call.data["switch_display"] = False
        await async_meter_pro_set_external_sensor_mac(call)
        mock_meter_pro_coordinator.device.set_external_sensor_mac.assert_awaited_once_with(
            mac_address="AA:BB:CC:DD:EE:FF",
            slot=1,
            switch_display=False,
        )


async def test_entity_registry_enabled_default_rules(mock_meter_pro_co2_coordinator):
    """Verify entity_registry_enabled_default rules.

    Verify the defaults for optional configuration entities.
    All other entities should be enabled by default.
    """
    coord = mock_meter_pro_co2_coordinator

    # Disabled by default
    assert SwitchBotMeterProCO2ThresholdGoodNumber(coord).entity_registry_enabled_default is True
    assert SwitchBotMeterProCO2ThresholdModerateNumber(coord).entity_registry_enabled_default is True
    assert SwitchBotMeterProCO2DisplayTimeOffsetNumber(coord).entity_registry_enabled_default is False
    assert SwitchBotMeterProWeatherConditionSelect(coord).entity_registry_visible_default is True
    assert SwitchBotMeterProCO2WeatherTemperatureNumber(coord).entity_registry_enabled_default is False
    assert SwitchBotMeterProCO2WeatherHumidityNumber(coord).entity_registry_enabled_default is False

    # Enabled by default
    assert SwitchBotMeterProComfortColdNumber(coord).entity_registry_enabled_default is True
    assert SwitchBotMeterProComfortHotNumber(coord).entity_registry_enabled_default is True
    assert SwitchBotMeterProComfortDryNumber(coord).entity_registry_enabled_default is True
    assert SwitchBotMeterProComfortWetNumber(coord).entity_registry_enabled_default is True
    assert SwitchBotMeterProTemperatureOffsetNumber(coord).entity_registry_enabled_default is True
    assert SwitchBotMeterProHumidityOffsetNumber(coord).entity_registry_enabled_default is True
    assert SwitchBotMeterProCO2TimeFormatSelect(coord).entity_registry_enabled_default is True
    assert SwitchBotMeterProDateFormatSelect(coord).entity_registry_enabled_default is True
    assert SwitchBotMeterProCO2BuzzerVolumeSelect(coord).entity_registry_enabled_default is True
    assert SwitchBotMeterProCO2UpdateIntervalSelect(coord).entity_registry_enabled_default is True
    assert SwitchBotMeterProTemperatureUpdateIntervalSelect(coord).entity_registry_enabled_default is True


async def test_firmware_version_in_device_info(mock_meter_pro_coordinator):
    """Test that firmware version is read from parsed_data and set on device_info."""
    mock_meter_pro_coordinator.device.parsed_data = {"firmware": 2.1}
    entity = SwitchBotMeterProBatteryIndicatorSwitch(mock_meter_pro_coordinator)
    assert entity.device_info["sw_version"] == "2.1"

    # Test dynamic update when firmware is populated later
    mock_meter_pro_coordinator.device.parsed_data = {}
    entity_dynamic = SwitchBotMeterProBatteryIndicatorSwitch(mock_meter_pro_coordinator)
    assert entity_dynamic.device_info.get("sw_version") is None

    mock_meter_pro_coordinator.device.parsed_data = {"firmware": 1.5}
    entity_dynamic._async_update_attrs()
    assert entity_dynamic.device_info["sw_version"] == "1.5"


async def test_firmware_diagnostic_sensor(mock_meter_pro_coordinator):
    """Test firmware diagnostic sensor."""
    mock_meter_pro_coordinator.device.parsed_data = {"firmware": 1.5}
    mock_meter_pro_coordinator.device.get_basic_info = AsyncMock(
        return_value={"firmware": 1.5, "battery": 90}
    )
    sensor = SwitchBotMeterProFirmwareSensor(mock_meter_pro_coordinator)
    assert sensor.unique_id == "aa:bb:cc:dd:ee:ff-firmware"
    assert sensor.native_value == "1.5"
    await sensor._async_read_value()
    mock_meter_pro_coordinator.device.get_basic_info.assert_awaited_once()


async def test_usb_c_status_binary_sensor(mock_meter_pro_co2_coordinator):
    """Test USB-C status diagnostic binary sensor."""
    mock_meter_pro_co2_coordinator.device.parsed_data = {"power_type_c": True}
    mock_meter_pro_co2_coordinator.device.get_power_status = AsyncMock(
        return_value={"plugged_in": True}
    )
    sensor = SwitchBotMeterProCO2PowerBinarySensor(mock_meter_pro_co2_coordinator)
    assert sensor.unique_id == "aa:bb:cc:dd:ee:ff-usb_c_status"
    assert sensor.is_on is True

    mock_meter_pro_co2_coordinator.device.get_power_status = AsyncMock(
        return_value={"plugged_in": False}
    )
    # A real device's _override_state updates parsed_data after the read.
    mock_meter_pro_co2_coordinator.device.parsed_data = {}
    await sensor._async_read_value()
    assert sensor.is_on is False


@pytest.mark.parametrize(("mode", "active"), [(0, False), (1, True), (2, True), (3, True), (4, None)])
async def test_active_alarm_modes(mock_meter_pro_coordinator, mode, active):
    from custom_components.switchbot_enhanced.binary_sensor import SwitchBotMeterProAlarmSensor

    sensor = SwitchBotMeterProAlarmSensor(mock_meter_pro_coordinator)
    mock_meter_pro_coordinator.device.get_active_alarm_status = AsyncMock(return_value={"raw": mode})
    await sensor._async_read_value()
    assert sensor.is_on is active

@pytest.mark.parametrize(("reachable", "unloading"), [(False, False), (True, True)])
async def test_manual_weather_guard(mock_meter_pro_co2_coordinator, reachable, unloading):
    coord = mock_meter_pro_co2_coordinator
    coord.unloading = unloading
    call = MagicMock(data={"device_id": "meter", "icon": "sunny"})
    with patch("custom_components.switchbot_enhanced.services._async_get_switchbot_entry_for_device_id",
               return_value=MagicMock(runtime_data=coord)), patch(
        "custom_components.switchbot_enhanced.services.bluetooth.async_ble_device_from_address",
        return_value=coord.ble_device if reachable else None,
    ):
        with pytest.raises(ServiceValidationError):
            await async_meter_pro_set_weather(call)
    coord.device.set_weather.assert_not_awaited()

@pytest.mark.parametrize("humidity_first", [False, True])
async def test_parallel_calibration_preserves_both_offsets(mock_meter_pro_coordinator, humidity_first):
    coordinator = mock_meter_pro_coordinator
    stored = {"temperature_offset": 0.0, "humidity_offset": 0}

    async def read():
        snapshot = stored.copy()
        await asyncio.sleep(0)
        return snapshot

    async def write(**offsets):
        stored.update(offsets)

    coordinator.device.get_temperature_humidity_offsets.side_effect = read
    coordinator.device.set_temperature_humidity_offsets.side_effect = write
    temperature = SwitchBotMeterProTemperatureOffsetNumber(coordinator)
    humidity = SwitchBotMeterProHumidityOffsetNumber(coordinator)
    with patch.object(temperature, "async_write_ha_state"), patch.object(humidity, "async_write_ha_state"):
        changes = [temperature.async_set_native_value(1.5), humidity.async_set_native_value(5)]
        if humidity_first:
            changes.reverse()
        await asyncio.gather(*changes)
    assert stored == {"temperature_offset": 1.5, "humidity_offset": 5}


async def test_failed_display_change_keeps_restore_state(mock_meter_pro_coordinator):
    coord = mock_meter_pro_coordinator
    entity = SwitchBotMeterProDisplaySourceSelect(coord)
    coord.device.get_device_settings.return_value = {"display_slots": []}
    with pytest.raises(ValueError, match="slot 2"):
        await entity.async_select_option("outdoor_meter")
    coord.forget_slot.assert_not_awaited()


async def test_switch_setup_removes_only_legacy_top_button_entries(mock_meter_pro_coordinator):
    from unittest.mock import call

    entry = MagicMock(entry_id="this_meter", runtime_data=mock_meter_pro_coordinator)
    registry = MagicMock()
    registry.async_get_entity_id.side_effect = ["switch.old_unit", "switch.old_source"]
    registry.async_get.side_effect = [
        MagicMock(config_entry_id=entry.entry_id), MagicMock(config_entry_id="other_meter")
    ]
    with patch("custom_components.switchbot_enhanced.switch.er.async_get", return_value=registry):
        await async_setup_switch(MagicMock(), entry, MagicMock())
    assert registry.async_remove.call_args_list == [call("switch.old_unit")]


@pytest.mark.parametrize(("option", "expected_out"), [("local_weather", True), ("outdoor_meter", True), ("sensor", False)])
async def test_display_source_auto_icon(mock_meter_pro_co2_coordinator, option, expected_out):
    coord = mock_meter_pro_co2_coordinator
    coord.config_entry.options = {"auto_display_icon": True}
    coord.device.get_device_settings.return_value = {
        "display_slots": [{}, {"outdoor_icon": not expected_out}],
        "external_sensor_mac_2": "11:22:33:44:55:66",
    }
    entity = SwitchBotMeterProDisplaySourceSelect(coord)
    with patch.object(entity, "async_write_ha_state"):
        await entity.async_select_option(option)
    sent = coord.device.set_display_source.await_args.kwargs
    assert sent["slot"] == 2
    assert sent["outdoor_icon"] is expected_out


async def test_automatic_weather_blocks_manual_controls(mock_meter_pro_co2_coordinator):
    coord = mock_meter_pro_co2_coordinator
    coord.config_entry.options = {"weather_sync_enabled": True, "weather_entity": "weather.home"}
    condition = SwitchBotMeterProWeatherConditionSelect(coord)
    assert condition.entity_registry_visible_default is False
    assert condition.options == ["automatic"]
    assert condition.current_option == "automatic"
    await condition.async_select_option("automatic")
    call = MagicMock(data={"device_id": "meter", "icon": "sunny"})
    with patch("custom_components.switchbot_enhanced.services._async_get_switchbot_entry_for_device_id",
               return_value=MagicMock(runtime_data=coord)):
        for change in (
            lambda: condition.async_select_option("sunny"),
            lambda: SwitchBotMeterProCO2WeatherTemperatureNumber(coord).async_set_native_value(19),
            lambda: SwitchBotMeterProCO2WeatherHumidityNumber(coord).async_set_native_value(55),
            lambda: async_meter_pro_set_weather(call),
        ):
            with pytest.raises(ServiceValidationError) as error:
                await change()
            assert error.value.translation_key == "weather_controlled_automatically"
    coord.device.set_weather.assert_not_awaited()


def test_display_controls_restore_visibility_without_overwriting_user_hiding():
    from homeassistant.helpers.entity_registry import RegistryEntryHider
    from custom_components.switchbot_enhanced.entity import sync_config_control_visibility

    control = MagicMock()
    control.registry_entry.entity_id = "switch.display"
    with patch("custom_components.switchbot_enhanced.entity.er.async_get") as registry:
        control.registry_entry.hidden_by = None
        sync_config_control_visibility(control, False)
        registry.return_value.async_update_entity.assert_called_once_with(
            "switch.display", hidden_by=RegistryEntryHider.INTEGRATION
        )
        registry.return_value.async_update_entity.reset_mock()
        control.registry_entry.hidden_by = RegistryEntryHider.INTEGRATION
        sync_config_control_visibility(control, True)
        registry.return_value.async_update_entity.assert_called_once_with(
            "switch.display", hidden_by=None
        )
        registry.return_value.async_update_entity.reset_mock()
        control.registry_entry.hidden_by = RegistryEntryHider.USER
        sync_config_control_visibility(control, True)
        registry.return_value.async_update_entity.assert_not_called()


async def test_settings_read_does_not_wait_for_unknown_firmware(mock_meter_pro_coordinator):
    from custom_components.switchbot_enhanced.number import SwitchBotMeterProComfortColdNumber

    coord = mock_meter_pro_coordinator
    coord.device.parsed_data = {}
    entity = SwitchBotMeterProComfortColdNumber(coord)
    entity.hass = MagicMock()
    with patch("custom_components.switchbot_enhanced.entity.bluetooth.async_ble_device_from_address",
               return_value=coord.ble_device):
        await entity.async_update()

    coord.device.get_basic_info.assert_not_called()
    coord.device.get_comfortlevel.assert_awaited_once()
    assert entity.native_value == 20.0
