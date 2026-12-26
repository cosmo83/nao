import json
import struct
from datetime import date, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import MagicMock, patch

import pytest
from pydantic import ValidationError

from nao_core.config import NaoConfig
from nao_core.config.databases import DatabaseType, parse_database_config
from nao_core.config.databases.abapsql import (
    ABAP_SYSTEM_SCHEMAS,
    AbapSqlBackend,
    AbapSqlConfig,
    AbapSqlDatabaseContext,
    _decode_abap_date,
    _decode_abap_timestamp,
    _detect_abap_odbc_driver,
    _detect_sap_crypto_library,
)
from nao_core.deps import get_required_extras

HOST = "myXXXXXX-api.s4hana.cloud.sap"
DRIVER = "/path/to/ODBC_driver_for_ABAP.dylib"


def _abap_config(**overrides: Any) -> AbapSqlConfig:
    fields: dict[str, Any] = {
        "name": "s4hana-test",
        "host": HOST,
        "user": "SAP_USER",
        "password": "SAP_PASSWORD",
        "driver": DRIVER,
        **overrides,
    }
    return AbapSqlConfig(**fields)


def _fake_conn(schemas: list[str] | None = None, tables: list[str] | None = None):
    class FakeConn:
        def __init__(self) -> None:
            self.disconnected = False

        def list_databases(self) -> list[str]:
            return schemas or []

        def list_tables(self, database: str | None = None) -> list[str]:
            return tables or []

        def disconnect(self) -> None:
            self.disconnected = True

    return FakeConn()


def test_defaults_and_registry_round_trip():
    raw = {
        "type": "abapsql",
        "name": "s4hana",
        "host": HOST,
        "user": "SAP_USER",
        "password": "SAP_PASSWORD",
        "driver": DRIVER,
    }
    parsed = parse_database_config(raw)
    assert isinstance(parsed, AbapSqlConfig)
    assert parsed.port == 443
    assert parsed.client == "100"
    assert parsed.service_path == "/sap/bc/sql/sql1/sap/S_PRIVILEGED"
    assert parsed.language == "EN"
    assert parsed.uid_type == "alias"
    assert parsed.typemap == "semantic"
    assert parsed.trust_all is False
    assert parsed.crypto_library is None
    assert parsed.schema_name is None
    assert AbapSqlConfig.model_validate(parsed.model_dump()) == parsed
    assert any(choice.value == DatabaseType.ABAPSQL.value for choice in DatabaseType.choices())


@pytest.mark.parametrize(
    ("overrides", "match"),
    [
        pytest.param({"user": ""}, "user and password are required", id="empty_user"),
        pytest.param({"password": None}, "user and password must both be set", id="user_without_password"),
        pytest.param({"user": None}, "user and password must both be set", id="password_without_user"),
    ],
)
def test_invalid_credentials_raise(overrides, match):
    with pytest.raises(ValidationError, match=match):
        _abap_config(**overrides)


def test_resolve_credentials_from_env(monkeypatch):
    monkeypatch.setenv("ABAPSQL_USER", "ENV_USER")
    monkeypatch.setenv("ABAPSQL_PASSWORD", "ENV_PASS")
    config = _abap_config(user=None, password=None, destination_name="S4_ABAP_SQL")
    assert config.resolve_credentials() == ("ENV_USER", "ENV_PASS")
    odbc = config.build_odbc_string()
    assert "UID=ENV_USER;" in odbc
    assert "PWD=ENV_PASS;" in odbc


def test_resolve_credentials_from_custom_env_vars(monkeypatch):
    monkeypatch.setenv("MY_SAP_USER", "CUSTOM_USER")
    monkeypatch.setenv("MY_SAP_PASS", "CUSTOM_PASS")
    config = _abap_config(user=None, password=None, user_env="MY_SAP_USER", password_env="MY_SAP_PASS")
    assert config.resolve_credentials() == ("CUSTOM_USER", "CUSTOM_PASS")


def test_resolve_credentials_from_btp_destination_vcap(monkeypatch):
    for var in ("ABAPSQL_USER", "ABAPSQL_PASSWORD"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv(
        "VCAP_SERVICES",
        json.dumps(
            {
                "destination": [
                    {
                        "credentials": {
                            "uri": "https://destination.example.com",
                            "url": "https://auth.example.com",
                            "clientid": "dest-client",
                            "clientsecret": "dest-secret",
                        }
                    }
                ]
            }
        ),
    )
    mock_post_resp = MagicMock()
    mock_post_resp.json.return_value = {"access_token": "tok-123"}
    mock_get_resp = MagicMock()
    mock_get_resp.json.return_value = {
        "destinationConfiguration": {"Name": "S4_ABAP_SQL", "User": "DEST_USER", "Password": "DEST_PASS"}
    }

    with (
        patch("nao_core.config.databases.abapsql.httpx.post", return_value=mock_post_resp) as mock_post,
        patch("nao_core.config.databases.abapsql.httpx.get", return_value=mock_get_resp) as mock_get,
    ):
        config = _abap_config(user=None, password=None, destination_name="S4_ABAP_SQL")
        assert config.resolve_credentials() == ("DEST_USER", "DEST_PASS")

    assert mock_post.call_args.args[0] == "https://auth.example.com/oauth/token"
    assert mock_post.call_args.kwargs["auth"] == ("dest-client", "dest-secret")
    assert (
        mock_get.call_args.args[0]
        == "https://destination.example.com/destination-configuration/v1/destinations/S4_ABAP_SQL"
    )
    assert mock_get.call_args.kwargs["headers"] == {"Authorization": "Bearer tok-123"}


def test_resolve_credentials_from_btp_destination_env_fallback(monkeypatch):
    for var in ("ABAPSQL_USER", "ABAPSQL_PASSWORD", "VCAP_SERVICES"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("DESTINATION_URL", "https://destination.example.com/")
    monkeypatch.setenv("DESTINATION_TOKEN_URL", "https://auth.example.com/oauth/token")
    monkeypatch.setenv("DESTINATION_CLIENT_ID", "dest-client")
    monkeypatch.setenv("DESTINATION_CLIENT_SECRET", "dest-secret")

    mock_post_resp = MagicMock()
    mock_post_resp.json.return_value = {"access_token": "tok-456"}
    mock_get_resp = MagicMock()
    mock_get_resp.json.return_value = {
        "destinationConfiguration": {"User": "ENV_DEST_USER", "Password": "ENV_DEST_PASS"}
    }

    with (
        patch("nao_core.config.databases.abapsql.httpx.post", return_value=mock_post_resp) as mock_post,
        patch("nao_core.config.databases.abapsql.httpx.get", return_value=mock_get_resp),
    ):
        config = _abap_config(user=None, password=None, destination_name="S4_ABAP_SQL")
        assert config.resolve_credentials() == ("ENV_DEST_USER", "ENV_DEST_PASS")

    assert mock_post.call_args.args[0] == "https://auth.example.com/oauth/token"


def test_resolve_credentials_missing_raises(monkeypatch):
    for var in ("ABAPSQL_HOST", "ABAPSQL_USER", "ABAPSQL_PASSWORD", "VCAP_SERVICES", "DESTINATION_URL"):
        monkeypatch.delenv(var, raising=False)
    config = _abap_config(user=None, password=None)
    with pytest.raises(ValueError, match="ABAP SQL credentials not found"):
        config.resolve_credentials()


def test_resolve_connection_params_host_from_env(monkeypatch):
    monkeypatch.setenv("ABAPSQL_HOST", "env-api.s4hana.cloud.sap")
    monkeypatch.setenv("ABAPSQL_USER", "ENV_USER")
    monkeypatch.setenv("ABAPSQL_PASSWORD", "ENV_PASS")
    config = _abap_config(host=None, user=None, password=None)
    assert config.resolve_connection_params() == ("env-api.s4hana.cloud.sap", "ENV_USER", "ENV_PASS")
    odbc = config.build_odbc_string()
    assert "HOST=env-api.s4hana.cloud.sap;" in odbc
    assert "UID=ENV_USER;" in odbc
    assert "PWD=ENV_PASS;" in odbc


def test_resolve_connection_params_from_btp_destination_url(monkeypatch):
    for var in ("ABAPSQL_HOST", "ABAPSQL_USER", "ABAPSQL_PASSWORD"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv(
        "VCAP_SERVICES",
        json.dumps(
            {
                "destination": [
                    {
                        "credentials": {
                            "uri": "https://destination.example.com",
                            "url": "https://auth.example.com",
                            "clientid": "dest-client",
                            "clientsecret": "dest-secret",
                        }
                    }
                ]
            }
        ),
    )
    mock_post_resp = MagicMock()
    mock_post_resp.json.return_value = {"access_token": "tok-123"}
    mock_get_resp = MagicMock()
    mock_get_resp.json.return_value = {
        "destinationConfiguration": {
            "Name": "S4_ABAP_SQL",
            "URL": "https://dest-api.s4hana.cloud.sap:443/sap/bc/sql",
            "User": "DEST_USER",
            "Password": "DEST_PASS",
        }
    }

    with (
        patch("nao_core.config.databases.abapsql.httpx.post", return_value=mock_post_resp),
        patch("nao_core.config.databases.abapsql.httpx.get", return_value=mock_get_resp) as mock_get,
    ):
        config = _abap_config(host=None, user=None, password=None, destination_name="S4_ABAP_SQL")
        assert config.resolve_connection_params() == ("dest-api.s4hana.cloud.sap", "DEST_USER", "DEST_PASS")
        odbc = config.build_odbc_string()
        assert "HOST=dest-api.s4hana.cloud.sap;" in odbc
    assert mock_get.call_count == 2


def test_resolve_connection_params_missing_host_raises(monkeypatch):
    for var in ("ABAPSQL_HOST", "VCAP_SERVICES", "DESTINATION_URL"):
        monkeypatch.delenv(var, raising=False)
    monkeypatch.setenv("ABAPSQL_USER", "ENV_USER")
    monkeypatch.setenv("ABAPSQL_PASSWORD", "ENV_PASS")
    config = _abap_config(host=None, user=None, password=None)
    with pytest.raises(ValueError, match="ABAP SQL host not found"):
        config.resolve_connection_params()


def test_build_odbc_string_matches_sap_format():
    config = _abap_config(
        client="200",
        crypto_library="/path/to/libsapcrypto.dylib",
        trust_all=True,
    )
    odbc = config.build_odbc_string()
    assert odbc == (
        f"Driver={DRIVER};"
        f"HOST={HOST};"
        "PORT=443;"
        "CLIENT=200;"
        "UID=SAP_USER;"
        "PWD=SAP_PASSWORD;"
        "SERVICEPATH=/sap/bc/sql/sql1/sap/S_PRIVILEGED;"
        "LANGUAGE=EN;"
        "UidType=alias;"
        "Typemap=semantic;"
        "CryptoLibrary=/path/to/libsapcrypto.dylib;"
        "TrustAll=true"
    )


def test_build_odbc_string_omits_optional_fields_and_escapes_special_chars():
    config = _abap_config(user="user=name", password="p;ss}word")
    odbc = config.build_odbc_string()
    assert "UID={user=name}" in odbc
    assert "PWD={p;ss}}word}" in odbc
    assert "CryptoLibrary=" not in odbc
    assert "TrustAll=" not in odbc


def test_detect_abap_odbc_driver_handles_oserror_and_fallback(monkeypatch):
    def raise_permission_error(self: Path) -> bool:
        raise PermissionError("blocked")

    monkeypatch.setattr(Path, "exists", raise_permission_error)
    detected = _detect_abap_odbc_driver()
    assert detected.endswith("ODBC_driver_for_ABAP/ODBC_driver_for_ABAP.dylib")


def test_get_database_name_uses_client():
    assert _abap_config(client="300").get_database_name() == "ABAP_CLIENT_300"


def test_get_schemas_filters_system_schemas():
    config = _abap_config()
    conn = _fake_conn(schemas=["SAPHANADB", *sorted(ABAP_SYSTEM_SCHEMAS), "ZCUSTOM"])
    assert "SYS_REPLICATION" in ABAP_SYSTEM_SCHEMAS
    assert config.get_schemas(conn) == ["SAPHANADB", "ZCUSTOM"]


def test_get_schemas_returns_explicit_schema_name():
    config = _abap_config(schema_name="SAPHANADB")
    assert config.get_schemas(_fake_conn(schemas=["OTHER"])) == ["SAPHANADB"]


def test_context_sql_helpers():
    config = _abap_config()
    ctx = config.create_context(_fake_conn(), "SAPHANADB", 'MARA"1')
    assert isinstance(ctx, AbapSqlDatabaseContext)
    assert ctx._quote('MARA"1') == '"MARA""1"'
    assert ctx._cast_float('"PRICE"') == 'CAST("PRICE" AS DOUBLE)'
    assert ctx._stddev('"PRICE"') == 'STDDEV("PRICE")'
    top_values = ctx._build_top_values_query({"name": "MATNR"})
    assert 'SELECT "MATNR" AS value, COUNT(*) AS cnt' in top_values
    assert 'FROM "SAPHANADB"."MARA""1"' in top_values
    assert "LIMIT 10" in top_values


def test_abapsql_backend_uses_pyodbc_catalog_without_tsql(monkeypatch):
    executed: list[str] = []

    class FakeCursor:
        description = [("MATNR",), ("DESC",)]

        def execute(self, sql: str):
            executed.append(sql)
            return self

        def tables(self, **kwargs):
            self._tables_kwargs = kwargs
            return self

        def columns(self, **kwargs):
            self._columns_kwargs = kwargs
            return self

        def fetchall(self):
            if hasattr(self, "_columns_kwargs"):
                return [SimpleNamespace(column_name="MATNR", type_name="NVARCHAR", nullable=0, remarks="Material")]
            if hasattr(self, "_tables_kwargs"):
                return [
                    SimpleNamespace(table_schem="SAPHANADB", table_name="MARA"),
                    SimpleNamespace(table_schem="SYS", table_name="TABLES"),
                ]
            return [("100", "Bolt")]

        def fetchone(self):
            return (42,)

    class FakeOdbcConn:
        def __init__(self) -> None:
            self.closed = False
            self.converters: dict[int, Any] = {}

        def add_output_converter(self, sqltype: int, func: Any) -> None:
            self.converters[sqltype] = func

        def cursor(self):
            return FakeCursor()

        def close(self) -> None:
            self.closed = True

    fake_odbc = FakeOdbcConn()
    monkeypatch.setattr("pyodbc.connect", lambda _conn_str: fake_odbc)

    config = _abap_config()
    backend = config.connect()
    assert isinstance(backend, AbapSqlBackend)
    assert set(fake_odbc.converters) == {91, 93}
    assert executed == []
    assert config.get_schemas(backend) == ["SAPHANADB"]
    assert backend.list_tables(database="SAPHANADB") == ["MARA", "TABLES"]
    assert backend.list_columns("MARA", schema="SAPHANADB") == [
        {"name": "MATNR", "type": "NVARCHAR", "nullable": False, "description": "Material"}
    ]

    ctx = config.create_context(backend, "SAPHANADB", "MARA")
    assert ctx.columns() == [{"name": "MATNR", "type": "NVARCHAR", "nullable": False, "description": "Material"}]
    assert ctx.row_count() == 42
    assert ctx.preview(5) == [{"MATNR": "100", "DESC": "Bolt"}]
    assert all("SET DATEFIRST" not in sql for sql in executed)
    assert any("LIMIT 5" in sql for sql in executed)

    backend.disconnect()
    assert fake_odbc.closed is True


def test_detect_sap_crypto_library_finds_sibling(tmp_path):
    driver = tmp_path / "ODBC_driver_for_ABAP.dylib"
    crypto = tmp_path / "libsapcrypto.dylib"
    driver.touch()
    crypto.touch()
    assert _detect_sap_crypto_library(str(driver)) == str(crypto)


@pytest.mark.parametrize(
    ("raw_value", "expected"),
    [
        pytest.param(None, None, id="none"),
        pytest.param(b"", None, id="empty"),
        pytest.param(struct.pack("<hHH", 0, 0, 0), None, id="initial_date_struct"),
        pytest.param(struct.pack("<hHH", 2026, 12, 25), date(2026, 12, 25), id="valid_date_struct"),
        pytest.param(b"0000-00-00", None, id="initial_date_text"),
        pytest.param(b"2026-12-25", date(2026, 12, 25), id="valid_date_text"),
    ],
)
def test_decode_abap_date(raw_value, expected):
    assert _decode_abap_date(raw_value) == expected


@pytest.mark.parametrize(
    ("raw_value", "expected"),
    [
        pytest.param(None, None, id="none"),
        pytest.param(struct.pack("<hHHHHHI", 0, 0, 0, 0, 0, 0, 0), None, id="initial_timestamp_struct"),
        pytest.param(
            struct.pack("<hHHHHHI", 2026, 12, 25, 13, 6, 7, 123456000),
            datetime(2026, 12, 25, 13, 6, 7, 123456),
            id="valid_timestamp_struct",
        ),
        pytest.param(b"0000-00-00 00:00:00", None, id="initial_timestamp_text"),
        pytest.param(
            b"2026-12-25 13:06:07.123456", datetime(2026, 12, 25, 13, 6, 7, 123456), id="valid_timestamp_text"
        ),
    ],
)
def test_decode_abap_timestamp(raw_value, expected):
    assert _decode_abap_timestamp(raw_value) == expected


def test_check_connection_success_and_disconnect(monkeypatch):
    conn = _fake_conn(schemas=["SAPHANADB", "SYS"])
    monkeypatch.setattr(AbapSqlConfig, "connect", lambda self: conn)
    ok, msg = _abap_config().check_connection()
    assert ok is True
    assert "1 schemas found" in msg
    assert conn.disconnected is True


def test_check_connection_with_schema(monkeypatch):
    conn = _fake_conn(tables=["MARA", "VBAK"])
    monkeypatch.setattr(AbapSqlConfig, "connect", lambda self: conn)
    ok, msg = _abap_config(schema_name="SAPHANADB").check_connection()
    assert ok is True
    assert "2 tables found in schema 'SAPHANADB'" in msg
    assert conn.disconnected is True


def test_check_connection_failure(monkeypatch):
    def fail(self):
        raise RuntimeError("driver load failed")

    monkeypatch.setattr(AbapSqlConfig, "connect", fail)
    ok, msg = _abap_config().check_connection()
    assert ok is False
    assert "driver load failed" in msg


def test_get_required_extras_maps_abapsql_to_mssql():
    nao_config = NaoConfig(project_name="test", databases=[_abap_config()])
    assert get_required_extras(nao_config) == ["mssql"]
