"""Verify the enhanced dependency does not shadow core PySwitchbot."""
import importlib


def test_library_isolation():
    official = importlib.import_module("switchbot")
    enhanced = importlib.import_module("custom_components.switchbot_enhanced._vendor.switchbot")
    assert official is not enhanced
    assert official.SwitchbotDevice is not enhanced.SwitchbotDevice
    assert enhanced.MeterProWeatherIcon is not None
    assert enhanced.MeterProDisplaySource is not None
    assert callable(enhanced.SwitchbotMeterProCO2.set_weather)
    assert callable(enhanced.SwitchbotMeterProCO2.set_display_source)
    assert importlib.import_module("switchbot") is official
