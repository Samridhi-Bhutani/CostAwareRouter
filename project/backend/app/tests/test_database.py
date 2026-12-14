from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from sqlalchemy.exc import OperationalError

from backend.app import database


@pytest.fixture
def mysql_setup(monkeypatch):
    url = "mysql+pymysql://router_dev@localhost/cost_aware_router_dev"
    settings = SimpleNamespace(mysql_url=lambda: url, sqlite_url=lambda: "sqlite://",
                               allow_sqlite_fallback=False)
    engine = Mock(dialect=SimpleNamespace(name="mysql"))
    connect = Mock(return_value=engine)
    inspector = Mock()
    inspector.get_table_names.return_value = [*database.Base.metadata.tables, "query_telemetry"]
    inspector.get_columns.side_effect = lambda name: [
        {"name": column.name} for column in database.Base.metadata.tables[name].columns
    ]
    monkeypatch.setattr(database, "DB", database._DB())
    monkeypatch.setattr(database, "get_settings", lambda: settings)
    monkeypatch.setattr(database, "_try_engine", connect)
    monkeypatch.setattr(database, "inspect", Mock(return_value=inspector))
    return url, settings, engine, connect, inspector


def test_mysql_uses_schema_connection_without_ddl(mysql_setup):
    url, _, engine, connect, _ = mysql_setup
    assert database.init_db() == "mysql"
    connect.assert_called_once_with(url, connect_args={"connect_timeout": 3})
    assert not engine.mock_calls
    assert database.DB.session_factory is not None


def test_mysql_missing_columns_surfaces_drift_without_fallback(mysql_setup):
    _, settings, engine, connect, inspector = mysql_setup
    settings.allow_sqlite_fallback = True
    get_columns = inspector.get_columns.side_effect
    inspector.get_columns.side_effect = lambda name: [
        col for col in get_columns(name) if (name, col["name"]) != ("query_logs", "source")
    ]
    assert database.init_db() == "unavailable"
    assert "query_logs.source" in database.DB.error
    assert database.DB.session_factory is None
    assert connect.call_count == 1
    engine.dispose.assert_called_once()


def test_mysql_connection_failure_respects_disabled_fallback(mysql_setup):
    _, _, _, connect, _ = mysql_setup
    connect.side_effect = OperationalError(None, None, Exception("connection failed"))
    assert database.init_db() == "unavailable"
    assert connect.call_count == 1
    assert database.DB.session_factory is None
