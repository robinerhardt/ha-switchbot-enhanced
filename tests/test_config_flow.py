"""Config flow tests for the weather-sync options."""

from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.switchbot_enhanced.config_flow import SwitchbotOptionsFlowHandler
from custom_components.switchbot_enhanced.const import (
    CONF_RETRY_COUNT,
    CONF_WEATHER_ENTITY,
    CONF_WEATHER_RESTORE_SOURCE,
    CONF_WEATHER_STALE_AFTER,
    CONF_WEATHER_SYNC_CLOCK,
    CONF_WEATHER_SYNC_ENABLED,
    CONF_WEATHER_UPDATE_INTERVAL,
    DEFAULT_RETRY_COUNT,
    DEFAULT_WEATHER_RESTORE_SOURCE,
    DEFAULT_WEATHER_STALE_AFTER,
    DEFAULT_WEATHER_SYNC_CLOCK,
    DEFAULT_WEATHER_UPDATE_INTERVAL,
    SupportedModels,
)


def _options_flow(model: str, options: dict | None = None):
    flow = SwitchbotOptionsFlowHandler()
    flow.handler = "entry_id"
    flow.hass = MagicMock()
    flow.hass.config_entries.async_get_known_entry.return_value = MagicMock(
        data={"sensor_type": model}, options=options or {}
    )
    return flow


@pytest.mark.parametrize("model", [SupportedModels.METER_PRO_CO2])
async def test_co2_options_include_safe_weather_defaults(model):
    """New weather options default off and preserve the requested defaults."""
    result = await _options_flow(model).async_step_init()
    values = result["data_schema"]({})

    assert values[CONF_RETRY_COUNT] == DEFAULT_RETRY_COUNT
    assert CONF_WEATHER_SYNC_ENABLED not in values
    assert values["auto_display_icon"] is True
    assert values[CONF_WEATHER_UPDATE_INTERVAL] == DEFAULT_WEATHER_UPDATE_INTERVAL
    assert values[CONF_WEATHER_STALE_AFTER] == DEFAULT_WEATHER_STALE_AFTER
    assert values[CONF_WEATHER_SYNC_CLOCK] is DEFAULT_WEATHER_SYNC_CLOCK
    assert values[CONF_WEATHER_RESTORE_SOURCE] is DEFAULT_WEATHER_RESTORE_SOURCE
    assert CONF_WEATHER_ENTITY not in values
    schema_keys = {getattr(key, "schema", key) for key in result["data_schema"].schema}
    assert CONF_WEATHER_ENTITY in schema_keys


async def test_regular_meter_options_do_not_offer_weather_sync():
    """Weather automation is hidden for models without library support."""
    result = await _options_flow(SupportedModels.METER_PRO).async_step_init()
    values = result["data_schema"]({})

    assert values == {CONF_RETRY_COUNT: DEFAULT_RETRY_COUNT, CONF_WEATHER_SYNC_CLOCK: True, "clock_sync_interval": 60, "clock_time_zone": "", "auto_display_icon": True}


async def test_clearing_weather_entity_disables_automatic_uploads():
    flow = _options_flow(SupportedModels.METER_PRO_CO2, {CONF_WEATHER_ENTITY: "weather.home"})
    form = await flow.async_step_init()
    assert CONF_WEATHER_ENTITY not in form["data_schema"]({})
    result = await flow.async_step_init({CONF_RETRY_COUNT: DEFAULT_RETRY_COUNT})
    assert CONF_WEATHER_ENTITY not in result["data"]


@pytest.mark.parametrize("source", ["user", "bluetooth", "import"])
async def test_setup_continues_in_standard_options_dialog(source):
    from homeassistant.config_entries import FlowType
    from custom_components.switchbot_enhanced.config_flow import SwitchbotConfigFlow

    flow = SwitchbotConfigFlow()
    flow.context = {"source": source}
    flow.hass = MagicMock()
    flow.hass.config_entries.options.async_init = AsyncMock(return_value={"flow_id": "options-id"})
    result = {"result": MagicMock(entry_id="new-meter")}

    finished = await flow.async_on_create_entry(result)
    if source == "import":
        assert "next_flow" not in finished
        flow.hass.config_entries.options.async_init.assert_not_awaited()
    else:
        assert finished["next_flow"] == (FlowType.OPTIONS_FLOW, "options-id")
        flow.hass.config_entries.options.async_init.assert_awaited_once_with("new-meter")


def test_discovery_model_allowlist():
    from custom_components.switchbot_enhanced.const import SUPPORTED_MODEL_TYPES, SwitchbotModel

    assert set(SUPPORTED_MODEL_TYPES) == {SwitchbotModel.METER_PRO, SwitchbotModel.METER_PRO_CO2}


@pytest.mark.parametrize(("weather_enabled", "expected"), [(True, (True, 30)), (False, (False, 60))])
def test_clock_migration_preserves_effective_schedule(weather_enabled, expected):
    from custom_components.switchbot_enhanced.const import clock_options

    assert clock_options({CONF_WEATHER_SYNC_CLOCK: True, CONF_WEATHER_ENTITY: "weather.home",
                          CONF_WEATHER_SYNC_ENABLED: weather_enabled,
                          CONF_WEATHER_UPDATE_INTERVAL: 30}) == expected


def test_clock_default_and_explicit_disable():
    from custom_components.switchbot_enhanced.const import clock_options

    assert clock_options({}) == (True, 60)
    assert clock_options({CONF_WEATHER_SYNC_CLOCK: False}) == (False, 60)
    assert clock_options({CONF_WEATHER_SYNC_CLOCK: False, "clock_sync_interval": 45}) == (False, 45)

async def test_device_clock_accepts_tokyo_and_rejects_unknown_zone():
    flow = _options_flow(SupportedModels.METER_PRO)
    invalid = await flow.async_step_init({"clock_time_zone": "Japan/Tokyo"})
    assert invalid["errors"] == {"clock_time_zone": "invalid_clock_time_zone"}
    valid = await flow.async_step_init({"clock_time_zone": " Asia/Tokyo "})
    assert valid["data"]["clock_time_zone"] == "Asia/Tokyo"


@pytest.mark.parametrize("language", ["en", "de"])
async def test_co2_options_have_labels_and_descriptions_in_home_assistant(tmp_path, language):
    from pathlib import Path
    from shutil import copytree
    from homeassistant.core import HomeAssistant
    from homeassistant.helpers.translation import async_get_translations
    from homeassistant.loader import async_setup

    source = Path(__file__).resolve().parents[1] / "custom_components" / "switchbot_enhanced"
    package = tmp_path / "custom_components" / "switchbot_enhanced"
    copytree(source, package, ignore=lambda _, names: set(names) - {"manifest.json", "translations", "en.json", "de.json"})
    hass = HomeAssistant(str(tmp_path))
    async_setup(hass)
    try:
        labels = await async_get_translations(hass, language, "options", ["switchbot_enhanced"])
        form = await _options_flow(SupportedModels.METER_PRO_CO2).async_step_init()
        prefix = "component.switchbot_enhanced.options.step.init"
        for field in form["data_schema"].schema:
            assert labels[f"{prefix}.data.{field.schema}"]
            assert labels[f"{prefix}.data_description.{field.schema}"]
    finally:
        await hass.async_stop()


async def test_one_minute_display_rotation_is_configurable():
    flow = _options_flow(SupportedModels.METER_PRO_CO2)
    form = await flow.async_step_init()
    values = form["data_schema"]({"display_rotation_interval": 1})
    saved = await flow.async_step_init(values)
    assert saved["data"]["display_rotation_interval"] == 1
