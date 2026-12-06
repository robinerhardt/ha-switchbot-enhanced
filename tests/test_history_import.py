"""Check verified history imports against the Recorder hourly table in SQLite."""

from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.exceptions import ServiceValidationError

from custom_components.switchbot_enhanced import services


def _rows():
    return [
        {"timestamp": ts, "temperature": 10 + i, "humidity": 50, "co2": 500}
        for i, ts in enumerate(range(3600, 7200, 900))
    ]


def test_history_skips_partial_and_future_hours():
    rows = _rows()
    for incomplete in (rows[1:], rows[:-1], [rows[0], *rows[2:]]):
        assert services._complete_history_hours(incomplete, 900, 7200) == []
    assert services._complete_history_hours(rows, 900, 7199) == []


async def test_modified_preview_rejected():
    call = MagicMock(data={"preview_token": "previous"})
    call.hass.config.components = {"recorder"}
    with patch.object(services, "async_read_history", AsyncMock(return_value={"preview_token": "changed"})):
        with pytest.raises(ServiceValidationError) as error:
            await services.async_import_history(call)
    assert error.value.translation_key == "history_changed"


async def test_duplicate_import_updates_same_sqlite_hours(tmp_path):
    from homeassistant.components.recorder import statistics
    from homeassistant.components.recorder.db_schema import Statistics, StatisticsMeta
    from sqlalchemy import create_engine, select
    from sqlalchemy.orm import Session

    engine = create_engine(f"sqlite:///{tmp_path / 'history.db'}")
    StatisticsMeta.__table__.create(engine)
    Statistics.__table__.create(engine)
    recorder = MagicMock(max_bind_vars=999)
    meta_ids = {}
    def register_meta(session, meta, existing):
        key = meta["statistic_id"]
        return key, meta_ids.setdefault(key, len(meta_ids) + 1)
    recorder.statistics_meta_manager.update_or_add.side_effect = register_meta
    def import_batch(hass, meta, rows):
        with Session(engine) as session:
            statistics._import_statistics_with_session(recorder, session, meta, rows, Statistics)
            session.commit()

    call = MagicMock(data={"preview_token": "checked", "device_id": "meter"})
    call.hass.config.components = {"recorder"}
    entry = SimpleNamespace(entry_id="abc", title="Test meter")
    preview = {"preview_token": "checked", "records": _rows(), "range": {"step_seconds": 900}}
    try:
        with patch.object(services, "async_read_history", AsyncMock(return_value=preview)), patch.object(
            services, "_async_get_switchbot_entry_for_device_id", return_value=entry
        ), patch.object(statistics, "_async_import_statistics", side_effect=import_batch):
            for _ in range(2):
                result = await services.async_import_history(call)
                assert result["hours_queued"] == 1
        with Session(engine) as session:
            rows = session.scalars(select(Statistics).order_by(Statistics.metadata_id)).all()
            assert len(rows) == 3
            assert (rows[0].min, rows[0].mean, rows[0].max) == (10, 11.5, 13)
    finally:
        engine.dispose()
