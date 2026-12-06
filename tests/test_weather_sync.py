"""Tests for optional Home Assistant weather synchronization."""

from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from custom_components.switchbot_enhanced._vendor import switchbot
from custom_components.switchbot_enhanced._vendor.switchbot import MeterProDisplaySource
from custom_components.switchbot_enhanced.const import (
    CONF_WEATHER_ENTITY,
    CONF_WEATHER_RESTORE_SOURCE,
    CONF_WEATHER_STALE_AFTER,
)
from custom_components.switchbot_enhanced.weather_sync import (
    WeatherSynchronizer,
    _async_sync_clock,
    async_setup_clock_sync,
    async_setup_weather_sync,
    weather_values,
)
from homeassistant.const import UnitOfTemperature
from homeassistant.core import CoreState


def test_weather_values_converts_fahrenheit_and_skips_missing_or_invalid():
    """Convert valid units and leave missing or unsupported values out."""
    values = weather_values(
        {
            "condition": "partlycloudy",
            "temperature": 68,
            "temperature_unit": UnitOfTemperature.FAHRENHEIT,
            "humidity": 100,
        },
        UnitOfTemperature.CELSIUS,
    )

    assert values == {
        "icon": switchbot.MeterProWeatherIcon.PARTLY_CLOUDY,
        "temperature_c": pytest.approx(20),
    }
    assert weather_values({"temperature": True, "humidity": 0}, "°C") == {}


@pytest.mark.parametrize("ha_state,reachable", [(CoreState.starting, True), (CoreState.running, False)])
async def test_stale_weather_does_not_write_when_ha_or_ble_unavailable(
    ha_state, reachable
):
    """Stale cleanup requires both a running core and a reachable BLE device."""
    now = datetime.now(timezone.utc)
    state = SimpleNamespace(
        last_updated=now - timedelta(hours=4), state="sunny", attributes={}
    )
    device = MagicMock(spec=switchbot.SwitchbotMeterProCO2)
    device.get_device_settings = AsyncMock()
    device.set_weather = AsyncMock()
    coordinator = MagicMock(
        save_slots=AsyncMock(),
        device=device,
        ble_device=SimpleNamespace(address="AA:BB:CC:DD:EE:FF"),
        config_entry=SimpleMockEntry(
            {
                CONF_WEATHER_ENTITY: "weather.home",
                CONF_WEATHER_STALE_AFTER: 180,
            }
        ),
        device_name="Meter Pro CO2",
    )
    hass = MagicMock()
    hass.state = ha_state
    hass.states.get.return_value = state
    synchronizer = WeatherSynchronizer(hass, coordinator)

    with patch(
        "custom_components.switchbot_enhanced.weather_sync.bluetooth.async_ble_device_from_address",
        return_value=object() if reachable else None,
    ):
        await synchronizer.async_update(now)

    device.get_device_settings.assert_not_awaited()
    device.set_weather.assert_not_awaited()


class SimpleMockEntry:
    """Small config entry stand-in used by scheduler unit tests."""

    def __init__(self, options):
        self.options = options


async def test_stale_weather_hides_local_weather_slot_when_reachable():
    """Hide a stale weather slot only when both guards pass."""
    now = datetime.now(timezone.utc)
    state = SimpleNamespace(
        last_updated=now - timedelta(hours=4), state="sunny", attributes={}
    )
    device = MagicMock(spec=switchbot.SwitchbotMeterProCO2)
    device.get_device_settings = AsyncMock(
        return_value={
            "display_slots": [
                {"source": MeterProDisplaySource.LOCAL_WEATHER, "outdoor_icon": True}
            ]
        }
    )
    coordinator = MagicMock(
        save_slots=AsyncMock(),
        device=device,
        ble_device=SimpleNamespace(address="AA:BB:CC:DD:EE:FF"),
        config_entry=SimpleMockEntry(
            {
                CONF_WEATHER_ENTITY: "weather.home",
                CONF_WEATHER_STALE_AFTER: 180,
                CONF_WEATHER_RESTORE_SOURCE: False,
            }
        ),
        device_name="Meter Pro CO2",
    )
    hass = MagicMock()
    hass.state = CoreState.running
    hass.states.get.return_value = state

    with patch(
        "custom_components.switchbot_enhanced.weather_sync.bluetooth.async_ble_device_from_address",
        return_value=object(),
    ):
        await WeatherSynchronizer(hass, coordinator).async_update(now)

    device.set_display_source.assert_awaited_once_with(
        slot=1, source=MeterProDisplaySource.NONE, outdoor_icon=True
    )
    device.set_weather.assert_not_awaited()


def test_weather_timer_uses_configured_interval_and_is_opt_in(
    mock_meter_pro_co2_coordinator,
):
    """The timer is absent by default and uses the UI interval when enabled."""
    coordinator = mock_meter_pro_co2_coordinator
    hass = MagicMock()
    coordinator.config_entry.options = {
        "weather_sync_enabled": False,
        CONF_WEATHER_ENTITY: "weather.home",
    }
    with patch(
        "custom_components.switchbot_enhanced.weather_sync.async_track_time_interval"
    ) as track, patch("custom_components.switchbot_enhanced.weather_sync.async_at_started") as started:
        assert async_setup_weather_sync(hass, coordinator) is None
        track.assert_not_called()

        unsubscribe = MagicMock()
        coordinator.config_entry.options.pop("weather_sync_enabled")
        coordinator.config_entry.options.update(
            {"weather_update_interval": 15}
        )
        track.return_value = unsubscribe
        cleanup = async_setup_weather_sync(hass, coordinator)
        started.assert_called_once()
        cleanup()
        started.return_value.assert_called_once()
        unsubscribe.assert_called_once()

    assert track.call_args.args[2] == timedelta(minutes=15)


async def test_scheduler_uses_condition_from_state(mock_meter_pro_co2_coordinator):
    coordinator = mock_meter_pro_co2_coordinator
    coordinator.config_entry.options = {CONF_WEATHER_ENTITY: "weather.home"}
    now = datetime.now(timezone.utc)
    hass = MagicMock()
    hass.state = CoreState.running
    hass.states.get.return_value = SimpleNamespace(state="fog", last_updated=now, attributes={})
    with patch("custom_components.switchbot_enhanced.weather_sync.bluetooth.async_ble_device_from_address"):
        await WeatherSynchronizer(hass, coordinator).async_update(now)
    coordinator.device.set_weather.assert_awaited_once_with(icon=switchbot.MeterProWeatherIcon.CLOUDY)


async def test_restore_respects_manual_sensor(mock_meter_pro_co2_coordinator):
    coordinator = mock_meter_pro_co2_coordinator
    coordinator.config_entry.options = {CONF_WEATHER_RESTORE_SOURCE: True}
    coordinator.hidden_slots[1] = {"source": MeterProDisplaySource.LOCAL_WEATHER, "outdoor_icon": True}
    coordinator.device.get_device_settings.return_value = {
        "display_slots": [{"source": MeterProDisplaySource.SENSOR, "outdoor_icon": False}]
    }
    await WeatherSynchronizer(MagicMock(), coordinator)._async_restore_weather_slots(coordinator.device)
    coordinator.device.set_display_source.assert_not_awaited()
    assert not coordinator.hidden_slots


async def test_clock_corrects_zone_without_drift(mock_meter_pro_co2_device):
    now = dt = datetime.now(timezone.utc)
    device = mock_meter_pro_co2_device
    device.get_datetime_epoch.return_value = {"timestamp": int(now.timestamp()), "utc_offset_hours": -9}
    with patch("custom_components.switchbot_enhanced.weather_sync.dt_util.as_local", return_value=dt), patch(
        "custom_components.switchbot_enhanced.weather_sync.dt_util.utcnow", return_value=now
    ):
        await _async_sync_clock(device)
    device.set_datetime.assert_awaited_once_with(int(now.timestamp()), 0, 0)


async def test_unavailable_source_gets_grace_period(mock_meter_pro_co2_coordinator):
    coordinator = mock_meter_pro_co2_coordinator
    hass = MagicMock()
    hass.state = CoreState.running
    hass.states.get.return_value = None
    sync = WeatherSynchronizer(hass, coordinator)
    with patch("custom_components.switchbot_enhanced.weather_sync.bluetooth.async_ble_device_from_address"):
        await sync.async_update(sync.last_good + timedelta(minutes=179))
    coordinator.device.set_display_source.assert_not_awaited()


@pytest.mark.parametrize("page,valid", [(bytes.fromhex("961400961402000200"), True), (b"x", False)])
async def test_history_partial_page(mock_meter_pro_co2_coordinator, page, valid):
    from homeassistant.exceptions import ServiceValidationError
    from custom_components.switchbot_enhanced import services

    coord = mock_meter_pro_co2_coordinator
    coord.device.get_history_range.return_value = {
        "start_time": 100, "end_time": 100, "step_seconds": 60, "total_records": 1,
    }
    coord.device.get_history_page.return_value = page
    call = SimpleNamespace(hass=MagicMock(), data={"device_id": "test", "limit": 16})
    with patch.object(services, "_async_get_switchbot_entry_for_device_id", return_value=SimpleNamespace(runtime_data=coord)), patch.object(services.bluetooth, "async_ble_device_from_address"):
        if valid:
            rows = (await services.async_read_history(call))["records"]
            assert len(rows) == 1
            assert rows[0]["timestamp"] == 100
            assert rows[0]["temperature"] == 22
            assert rows[0]["co2"] == 512
        else:
            with pytest.raises(ServiceValidationError):
                await services.async_read_history(call)

def test_restart_keeps_weather_age_for_same_source(mock_meter_pro_co2_coordinator):
    coordinator = mock_meter_pro_co2_coordinator
    reference = datetime.now(timezone.utc) - timedelta(hours=4)
    coordinator.weather_reference = reference
    coordinator.weather_source = "weather.home"
    coordinator.config_entry.options = {CONF_WEATHER_ENTITY: "weather.home"}
    assert WeatherSynchronizer(MagicMock(), coordinator).last_good == reference
    coordinator.config_entry.options = {CONF_WEATHER_ENTITY: "weather.other"}
    assert WeatherSynchronizer(MagicMock(), coordinator).last_good > reference


@pytest.mark.parametrize("mode,on,reverse", [("off", False, False), ("inside", True, True), ("outside", True, False)])
async def test_configure_alarm(mock_meter_pro_co2_coordinator, mode, on, reverse):
    from custom_components.switchbot_enhanced import services

    entry = SimpleNamespace(runtime_data=mock_meter_pro_co2_coordinator)
    call = MagicMock(data={"device_id": "meter", "mode": mode, "low_ppm": 500, "high_ppm": 1800})
    with patch.object(services, "_async_get_switchbot_entry_for_device_id", return_value=entry), patch.object(
        services.bluetooth, "async_ble_device_from_address"
    ):
        await services.async_set_co2_alarm(call)
    entry.runtime_data.device.set_alert_co2.assert_awaited_once_with(
        on=on, reverse=reverse, co2_low=500, co2_high=1800
    )

@pytest.mark.parametrize("fixture", ["mock_meter_pro_coordinator", "mock_meter_pro_co2_coordinator"])
async def test_clock_timer_without_weather(request, fixture):
    coordinator = request.getfixturevalue(fixture)
    coordinator.config_entry.options = {"weather_sync_clock": True, "clock_sync_interval": 45}
    hass = MagicMock()
    hass.state = CoreState.running
    with patch("custom_components.switchbot_enhanced.weather_sync.async_track_time_interval") as track:
        assert async_setup_clock_sync(hass, coordinator) is track.return_value
    _, tick, interval = track.call_args.args
    assert interval == timedelta(minutes=45)
    with patch("custom_components.switchbot_enhanced.weather_sync.bluetooth.async_ble_device_from_address") as ble, patch(
        "custom_components.switchbot_enhanced.weather_sync._async_sync_clock"
    ) as sync:
        ble.return_value = None
        await tick(None)
        sync.assert_not_awaited()
        ble.return_value = coordinator.ble_device
        await tick(None)
        sync.assert_awaited_once()
    hass.states.get.assert_not_called()


@pytest.mark.parametrize(("offset", "delay", "correct"), [
    (-59, 0, False), (59, 0, False), (-60, 0, True), (60, 0, True),
    (70, 70, False), (-60, 10, True),
])
async def test_clock_ignores_transport_delay(mock_meter_pro_co2_device, offset, delay, correct):
    device = mock_meter_pro_co2_device
    start = datetime(2026, 12, 1, tzinfo=timezone.utc)
    end = start + timedelta(seconds=delay)
    device.get_datetime_epoch.return_value = {
        "timestamp": int(start.timestamp()) + offset, "utc_offset_hours": 0,
    }
    with patch("custom_components.switchbot_enhanced.weather_sync.dt_util.utcnow", side_effect=[start, end]), patch(
        "custom_components.switchbot_enhanced.weather_sync.dt_util.as_local", return_value=end
    ):
        await _async_sync_clock(device)
    if correct:
        device.set_datetime.assert_awaited_once_with(int(end.timestamp()), 0, 0)
    else:
        device.set_datetime.assert_not_awaited()


async def test_weather_upload_leaves_display_source_unchanged(mock_meter_pro_co2_coordinator):
    coordinator = mock_meter_pro_co2_coordinator
    coordinator.config_entry.options = {
        CONF_WEATHER_ENTITY: "weather.home",
    }
    now = datetime.now(timezone.utc)
    hass = MagicMock(state=CoreState.running)
    hass.states.get.return_value = SimpleNamespace(state="sunny", last_updated=now, attributes={})
    coordinator.device.get_device_settings.return_value = {
        "display_slots": [{"source": MeterProDisplaySource.SENSOR}] * 2
    }
    sync = WeatherSynchronizer(hass, coordinator)
    with patch("custom_components.switchbot_enhanced.weather_sync.bluetooth.async_ble_device_from_address"):
        await sync.async_update(now)
        await sync.async_update(now)
    coordinator.device.set_display_source.assert_not_awaited()
    assert coordinator.device.set_weather.await_count == 2


def test_device_clock_uses_selected_time_zone():
    from custom_components.switchbot_enhanced.weather_sync import clock_offset

    winter = datetime(2026, 12, 1, tzinfo=timezone.utc)
    summer = datetime(2026, 7, 1, tzinfo=timezone.utc)
    assert clock_offset(winter, "Asia/Tokyo") == (9, 0)
    assert clock_offset(winter, "Europe/Berlin") == (1, 0)
    assert clock_offset(summer, "Europe/Berlin") == (2, 0)


@pytest.mark.parametrize(("old_zone", "reload_ok", "writes"), [
    ("Europe/Berlin", True, True), ("Asia/Tokyo", True, False), ("Europe/Berlin", False, False),
])
async def test_saving_clock_zone_applies_it_once(mock_meter_pro_coordinator, old_zone, reload_ok, writes):
    from custom_components.switchbot_enhanced import _async_update_listener

    coord = mock_meter_pro_coordinator
    entry = coord.config_entry
    entry.options = {"clock_time_zone": "Asia/Tokyo", "weather_sync_clock": False}
    entry.runtime_data = coord
    hass = MagicMock(state=CoreState.running)
    hass.config_entries.async_reload = AsyncMock(return_value=reload_ok)
    now = datetime(2026, 12, 1, tzinfo=timezone.utc)

    with patch("custom_components.switchbot_enhanced.weather_sync.bluetooth.async_ble_device_from_address",
               return_value=coord.ble_device), patch(
        "custom_components.switchbot_enhanced.weather_sync.dt_util.utcnow", return_value=now
    ):
        await _async_update_listener(hass, entry, old_zone)

    if writes:
        coord.device.set_datetime.assert_awaited_once_with(int(now.timestamp()), 9, 0)
    else:
        coord.device.set_datetime.assert_not_awaited()


async def test_weather_upload_frequency_uses_usb_status_without_ble_poll(mock_meter_pro_co2_coordinator):
    coord = mock_meter_pro_co2_coordinator
    hass = MagicMock(state=CoreState.running)
    sync = WeatherSynchronizer(hass, coord)
    sync.async_update = AsyncMock()
    now = datetime.now(timezone.utc)
    coord.device.parsed_data = {}
    await sync.async_update_if_due(now)
    await sync.async_update_if_due(now + timedelta(minutes=15))
    sync.async_update.assert_awaited_once_with(now)

    coord.device.parsed_data = {"power_type_c": True}
    await sync.async_update_if_due(now + timedelta(minutes=15))
    assert sync.async_update.await_count == 2

    coord.device.parsed_data = {"power_type_c": False}
    await sync.async_update_if_due(now + timedelta(minutes=30))
    assert sync.async_update.await_count == 2
    await sync.async_update_if_due(now + timedelta(minutes=75))
    assert sync.async_update.await_count == 3


@pytest.mark.parametrize(("usb", "age", "source", "expected"), [
    (True, 1, MeterProDisplaySource.SENSOR, MeterProDisplaySource.LOCAL_WEATHER),
    (True, 1, MeterProDisplaySource.LOCAL_WEATHER, MeterProDisplaySource.SENSOR),
    (True, 1, MeterProDisplaySource.OUTDOOR_METER, None),
    (True, 180, MeterProDisplaySource.SENSOR, None),
    (False, 1, MeterProDisplaySource.SENSOR, None),
])
async def test_rotate_display_on_usb_only_with_fresh_weather(
    mock_meter_pro_co2_coordinator, usb, age, source, expected
):
    coord = mock_meter_pro_co2_coordinator
    coord.config_entry.options = {CONF_WEATHER_ENTITY: "weather.home"}
    coord.device.parsed_data = {"power_type_c": usb}
    coord.device.get_device_settings.return_value = {"display_slots": [{}, {"source": source}]}
    sync = WeatherSynchronizer(MagicMock(state=CoreState.running), coord)
    now = datetime.now(timezone.utc)
    sync.hass.states.get.return_value = SimpleNamespace(
        state="sunny", last_updated=now - timedelta(minutes=age), attributes={}
    )
    with patch("custom_components.switchbot_enhanced.weather_sync.bluetooth.async_ble_device_from_address",
               return_value=coord.ble_device):
        await sync.async_rotate_display(now)
    if expected is None:
        coord.device.set_display_source.assert_not_awaited()
    else:
        coord.device.set_display_source.assert_awaited_once_with(
            slot=2, source=expected, outdoor_icon=expected is MeterProDisplaySource.LOCAL_WEATHER
        )


async def test_rotation_updates_changed_weather_before_switching(mock_meter_pro_co2_coordinator):
    coord = mock_meter_pro_co2_coordinator
    coord.config_entry.options = {CONF_WEATHER_ENTITY: "weather.home"}
    coord.device.parsed_data = {"power_type_c": True}
    coord.device.get_device_settings.return_value = {
        "display_slots": [{}, {"source": MeterProDisplaySource.SENSOR}],
    }
    events = MagicMock()
    events.attach_mock(coord.device.set_weather, "weather")
    events.attach_mock(coord.device.set_display_source, "display")
    hass = MagicMock(state=CoreState.running)
    now = datetime.now(timezone.utc)
    state = SimpleNamespace(
        state="sunny", last_updated=now,
        attributes={"temperature": 12.01, "temperature_unit": UnitOfTemperature.CELSIUS},
    )
    hass.states.get.return_value = state
    sync = WeatherSynchronizer(hass, coord)
    with patch("custom_components.switchbot_enhanced.weather_sync.bluetooth.async_ble_device_from_address",
               return_value=coord.ble_device):
        await sync.async_update(now)
        events.reset_mock()
        state.attributes["temperature"] = 12.02
        await sync.async_rotate_display(now + timedelta(minutes=1))
        assert [event[0] for event in events.mock_calls] == ["display"]

        events.reset_mock()
        state.attributes["temperature"] = 12.5
        await sync.async_rotate_display(now + timedelta(minutes=2))
    assert [event[0] for event in events.mock_calls] == ["weather", "display"]
    coord.device.set_weather.assert_awaited_once_with(icon=switchbot.MeterProWeatherIcon.SUNNY, temperature_c=12.5)


async def test_weather_matching_device_needs_only_one_ble_read():
    meter = object.__new__(switchbot.SwitchbotMeterProCO2)
    from asyncio import Lock
    meter._operation_lock = Lock()
    meter._retry_count = 1
    meter._weather_command_locked = AsyncMock(return_value=bytes.fromhex("0101008c37"))
    await meter.set_weather(icon=switchbot.MeterProWeatherIcon.SUNNY, temperature_c=12, humidity=55)
    meter._weather_command_locked.assert_awaited_once_with("570f6906", 1)
