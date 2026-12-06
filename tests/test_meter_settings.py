"""Exercise documented meter packets at the simulated BLE transport boundary."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, call, patch

import pytest
from homeassistant.exceptions import ServiceValidationError

from custom_components.switchbot_enhanced import services
from custom_components.switchbot_enhanced._vendor.switchbot import SwitchbotMeterPro


@pytest.mark.parametrize(("channel", "low", "high", "expected"), [
    ("temperature", -2.5, 23.1, "570f68020134974615021e"),
    ("humidity", 20, 80, "570f680201439a50508214"),
])
async def test_alarm_preserves_other_channel(channel, low, high, expected):
    meter = object.__new__(SwitchbotMeterPro)
    meter._send_command = AsyncMock(side_effect=[bytes.fromhex("01339a4650821e00"), b"\x01"])
    await meter.set_climate_alarm(channel, "inside", low, high)
    assert meter._send_command.await_args_list == [call("570f69020100"), call(expected)]


@pytest.mark.parametrize(("channel", "low", "high"), [
    ("temperature", -21, 20), ("temperature", 0.25, 21), ("humidity", 20, 100),
    ("humidity", 20.5, 50), ("temperature", 25, 20),
])
async def test_invalid_alarm_never_connects(channel, low, high):
    meter = object.__new__(SwitchbotMeterPro)
    meter._send_command = AsyncMock()
    with pytest.raises(ValueError):
        await meter.set_climate_alarm(channel, "outside", low, high)
    meter._send_command.assert_not_awaited()


@pytest.mark.parametrize("actual", [60, 300])
async def test_usb_interval_requires_readback(mock_meter_pro_co2_coordinator, actual):
    coord = mock_meter_pro_co2_coordinator
    coord.device.get_co2_update_interval_plugged.return_value = actual
    request = MagicMock(data={"device_id": "meter", "seconds": 60})
    with patch.object(services, "_async_get_switchbot_entry_for_device_id",
                      return_value=SimpleNamespace(runtime_data=coord)), patch.object(
        services.bluetooth, "async_ble_device_from_address"
    ):
        if actual == 60:
            await services.async_set_usb_interval(request)
        else:
            with pytest.raises(ServiceValidationError):
                await services.async_set_usb_interval(request)
    coord.device.set_co2_update_interval_plugged.assert_awaited_once_with(60)


async def test_services_on_isolated_home_assistant(tmp_path):
    from homeassistant.core import HomeAssistant
    from custom_components.switchbot_enhanced.const import DOMAIN

    hass = HomeAssistant(str(tmp_path))
    try:
        services.async_setup_services(hass)
        registered = hass.services.async_services()[DOMAIN]
        assert registered["meter_pro_set_usb_interval"].schema(
            {"device_id": "test", "seconds": 65535}
        )["seconds"] == 65535
        with pytest.raises(services.vol.Invalid):
            registered["meter_pro_set_usb_interval"].schema({"device_id": "test", "seconds": 0})
    finally:
        await hass.async_stop()


async def test_comfort_profile_round_trip_near_zero():
    meter = object.__new__(SwitchbotMeterPro)
    meter._send_command = AsyncMock(side_effect=[bytes.fromhex("0101803c55002800"), b"\x01"])
    limits = await meter.get_comfortlevel()
    assert limits == {"cold": -0.5, "hot": 0.5, "dry": 40, "wet": 60}
    await meter.set_comfortlevel(**limits)
    assert meter._send_command.await_args_list == [
        call("570f69020101"), call("570f68020188803c550028")
    ]


@pytest.mark.parametrize(("tail", "date", "battery"), [
    (b"", None, None),
    (bytes.fromhex("003c00"), "mm_dd", None),
    (bytes.fromhex("003c010000"), "dd_mm", False),
    (bytes.fromhex("003c000001"), "mm_dd", True),
    (bytes.fromhex("003cff00ff"), None, None),
])
async def test_display_readback(mock_meter_pro_coordinator, tail, date, battery):
    from custom_components.switchbot_enhanced.select import SwitchBotMeterProDateFormatSelect
    from custom_components.switchbot_enhanced.switch import SwitchBotMeterProBatteryIndicatorSwitch

    meter = object.__new__(SwitchbotMeterPro)
    meter._send_command = AsyncMock(return_value=b"\x01" + bytes(14) + tail)
    settings = await meter.get_device_settings()
    assert len(settings["display_slots"]) == 2
    mock_meter_pro_coordinator.device.get_device_settings.return_value = settings
    date_entity = SwitchBotMeterProDateFormatSelect(mock_meter_pro_coordinator)
    battery_entity = SwitchBotMeterProBatteryIndicatorSwitch(mock_meter_pro_coordinator)
    await date_entity._async_read_value()
    await battery_entity._async_read_value()
    assert date_entity.current_option == date
    assert battery_entity.is_on is battery


async def test_usb_number_reads_confirmed_seconds(mock_meter_pro_co2_coordinator):
    from custom_components.switchbot_enhanced.number import USBIntervalNumber
    coord = mock_meter_pro_co2_coordinator
    entity = USBIntervalNumber(coord)
    coord.device.get_co2_update_interval_plugged.return_value = 7
    with patch.object(entity, "async_write_ha_state"):
        await entity.async_set_native_value(7)
    coord.device.set_co2_update_interval_plugged.assert_awaited_once_with(7)
    assert entity.native_value == 7


async def test_date_rejects_unconfirmed_change(mock_meter_pro_coordinator):
    from homeassistant.exceptions import HomeAssistantError
    from custom_components.switchbot_enhanced.select import SwitchBotMeterProDateFormatSelect
    coord = mock_meter_pro_coordinator
    entity = SwitchBotMeterProDateFormatSelect(coord)
    coord.device.get_device_settings.return_value = {"month_first": True}
    with patch.object(entity, "async_write_ha_state"), pytest.raises(HomeAssistantError):
        await entity.async_select_option("dd_mm")
    assert entity.current_option == "mm_dd"


@pytest.mark.parametrize(("volume", "mode", "temporary"), [
    (3, 0, "0302"), (3, 1, "0302"), (3, 2, "0301"), (1, 2, "0202"),
])
async def test_alarm_test_tone_restores_profile(volume, mode, temporary):
    meter = object.__new__(SwitchbotMeterPro)
    original = bytes((1, volume, mode))
    meter._send_command = AsyncMock(side_effect=[original, b"\x01\x00", b"\x01", b"\x01", original])
    with patch("custom_components.switchbot_enhanced._vendor.switchbot.devices.meter_pro.asyncio.sleep"):
        await meter.play_alarm_test_tone()
    assert meter._send_command.await_args_list == [
        call("570f690204"), call("570f690205"), call(f"570f680204{temporary}"),
        call(f"570f680204{volume:02x}{mode:02x}"), call("570f690204"),
    ]


async def test_alarm_test_tone_refuses_active_alarm():
    from custom_components.switchbot_enhanced._vendor.switchbot.devices.device import SwitchbotOperationError

    meter = object.__new__(SwitchbotMeterPro)
    meter._send_command = AsyncMock(side_effect=[b"\x01\x03\x02", b"\x01\x01"])
    with pytest.raises(SwitchbotOperationError, match="alarm is active"):
        await meter.play_alarm_test_tone()
    assert meter._send_command.await_count == 2
