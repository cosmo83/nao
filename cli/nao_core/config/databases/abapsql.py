from __future__ import annotations

import json
import os
import struct
from datetime import date, datetime
from typing import TYPE_CHECKING, Any, Literal, cast
from urllib.parse import urlsplit

import httpx
from pydantic import Field, model_validator

from nao_core.config.exceptions import InitError
from nao_core.ui import ask_text

if TYPE_CHECKING:
    from pyodbc import Connection as PyOdbcConnection

from .base import DatabaseConfig
from .context import DatabaseContext
from .fabric import _odbc_escape

# ABAP SQL system schemas that should be excluded from user data
ABAP_SYSTEM_SCHEMAS = frozenset(
    {
        "INFORMATION_SCHEMA",
        "SYS",
        "SYSTEM",
        "SYS_REPLICATION",
    }
)

DESTINATION_TIMEOUT_SECONDS = 30.0
DEFAULT_HOST_ENV = "ABAPSQL_HOST"
DEFAULT_USER_ENV = "ABAPSQL_USER"
DEFAULT_PASSWORD_ENV = "ABAPSQL_PASSWORD"


def _extract_host(raw_url: str) -> str:
    """Extract hostname from a URL (e.g. https://my-api.s4hana.cloud.sap:443/...) or bare host."""
    value = raw_url.strip()
    parsed = urlsplit(value if "://" in value else f"https://{value}")
    if not parsed.hostname:
        raise ValueError(f"Could not extract host from destination URL '{raw_url}'")
    return parsed.hostname


def _normalize_token_url(url: str) -> str:
    stripped = url.rstrip("/")
    return stripped if stripped.endswith("/oauth/token") else f"{stripped}/oauth/token"


def _load_destination_service_credentials() -> tuple[str, str, str, str]:
    """Read SAP BTP Destination service binding credentials from VCAP_SERVICES or DESTINATION_* env vars."""
    vcap_raw = os.environ.get("VCAP_SERVICES")
    if vcap_raw:
        try:
            vcap = json.loads(vcap_raw)
        except json.JSONDecodeError as exc:
            raise ValueError(f"Invalid VCAP_SERVICES JSON: {exc}") from exc
        bindings = vcap.get("destination") or []
        if bindings and isinstance(bindings[0], dict):
            creds = bindings[0].get("credentials") or {}
            uri = creds.get("uri")
            url = creds.get("url")
            client_id = creds.get("clientid")
            client_secret = creds.get("clientsecret")
            if uri and url and client_id and client_secret:
                return str(uri).rstrip("/"), _normalize_token_url(str(url)), str(client_id), str(client_secret)
            raise ValueError("VCAP_SERVICES destination binding is missing uri, url, clientid, or clientsecret")

    uri = os.environ.get("DESTINATION_URL")
    token_url = os.environ.get("DESTINATION_TOKEN_URL") or os.environ.get("DESTINATION_AUTH_URL")
    client_id = os.environ.get("DESTINATION_CLIENT_ID")
    client_secret = os.environ.get("DESTINATION_CLIENT_SECRET")

    missing = [
        name
        for name, value in (
            ("DESTINATION_URL", uri),
            ("DESTINATION_TOKEN_URL", token_url),
            ("DESTINATION_CLIENT_ID", client_id),
            ("DESTINATION_CLIENT_SECRET", client_secret),
        )
        if not value
    ]
    if missing:
        raise ValueError(
            "BTP Destination service credentials not found. Bind the destination service (VCAP_SERVICES) "
            f"or set {', '.join(missing)}."
        )
    return str(uri).rstrip("/"), _normalize_token_url(str(token_url)), str(client_id), str(client_secret)


def _fetch_btp_destination(destination_name: str) -> dict[str, Any]:
    """Fetch destinationConfiguration dict from an SAP BTP Destination."""
    uri, token_url, client_id, client_secret = _load_destination_service_credentials()

    token_response = httpx.post(
        token_url,
        auth=(client_id, client_secret),
        data={"grant_type": "client_credentials"},
        timeout=DESTINATION_TIMEOUT_SECONDS,
    )
    token_response.raise_for_status()
    access_token = token_response.json().get("access_token")
    if not access_token:
        raise ValueError("BTP Destination OAuth response did not include an access_token")

    dest_response = httpx.get(
        f"{uri}/destination-configuration/v1/destinations/{destination_name}",
        headers={"Authorization": f"Bearer {access_token}"},
        timeout=DESTINATION_TIMEOUT_SECONDS,
    )
    dest_response.raise_for_status()
    return dest_response.json().get("destinationConfiguration") or {}


def _detect_abap_odbc_driver() -> str:
    """Detect the ABAP SQL ODBC driver path.

    The ABAP SQL ODBC driver is typically a custom .dylib/.so file
    provided by SAP, not a system-wide driver.
    """
    from pathlib import Path

    # Common installation paths
    possible_paths: list[Path] = [
        Path("/opt/sap/odbc/ODBC_driver_for_ABAP.so"),
        Path.home() / "ODBC_driver_for_ABAP" / "ODBC_driver_for_ABAP.dylib",
        Path.home() / "ODBC_driver_for_ABAP" / "ODBC_driver_for_ABAP.so",
        Path("/usr/local/lib/ODBC_driver_for_ABAP.dylib"),
        Path("/usr/local/lib/ODBC_driver_for_ABAP.so"),
    ]

    for path in possible_paths:
        try:
            if path.exists():
                return str(path)
        except OSError:
            continue

    # Fallback to a default path
    return str(Path.home() / "ODBC_driver_for_ABAP" / "ODBC_driver_for_ABAP.dylib")


def _detect_sap_crypto_library(driver_path: str | None = None) -> str | None:
    """Detect the SAP cryptographic library path (libsapcrypto.dylib/.so)."""
    from pathlib import Path

    candidates: list[Path] = []
    if driver_path:
        driver_dir = Path(driver_path).parent
        candidates.extend(
            [
                driver_dir / "libsapcrypto.dylib",
                driver_dir / "libsapcrypto.so",
            ]
        )

    candidates.extend(
        [
            Path("/opt/sap/odbc/libsapcrypto.so"),
            Path.home() / "ODBC_driver_for_ABAP" / "libsapcrypto.dylib",
            Path.home() / "ODBC_driver_for_ABAP" / "libsapcrypto.so",
            Path("/usr/local/lib/libsapcrypto.dylib"),
            Path("/usr/local/lib/libsapcrypto.so"),
        ]
    )

    for path in candidates:
        try:
            if path.exists():
                return str(path)
        except OSError:
            continue

    return None


def _decode_abap_date(raw_value: bytes | None) -> date | str | None:
    """Convert ODBC SQL_TYPE_DATE bytes, mapping ABAP initial dates (year < 1) to None."""
    if not raw_value:
        return None
    if len(raw_value) == 6:
        year, month, day = struct.unpack("<hHH", raw_value)
        if year < 1:
            return None
        try:
            return date(year, month, day)
        except ValueError:
            return None
    text = raw_value.decode("utf-8", errors="ignore").strip()
    if not text or text.startswith("0000"):
        return None
    try:
        return date.fromisoformat(text[:10])
    except ValueError:
        return text


def _decode_abap_timestamp(raw_value: bytes | None) -> datetime | str | None:
    """Convert ODBC SQL_TYPE_TIMESTAMP bytes, mapping ABAP initial timestamps (year < 1) to None."""
    if not raw_value:
        return None
    if len(raw_value) == 16:
        year, month, day, hour, minute, second, fraction = struct.unpack("<hHHHHHI", raw_value)
        if year < 1:
            return None
        try:
            return datetime(year, month, day, hour, minute, second, fraction // 1000)
        except ValueError:
            return None
    text = raw_value.decode("utf-8", errors="ignore").strip()
    if not text or text.startswith("0000"):
        return None
    try:
        return datetime.fromisoformat(text.replace(" ", "T"))
    except ValueError:
        return text


def _register_date_converters(conn: PyOdbcConnection) -> None:
    """Register pyodbc output converters so ABAP 0000-00-00 dates don't raise ValueError."""
    import pyodbc

    conn.add_output_converter(pyodbc.SQL_TYPE_DATE, _decode_abap_date)
    conn.add_output_converter(pyodbc.SQL_TYPE_TIMESTAMP, _decode_abap_timestamp)


class AbapSqlBackend:
    """Lightweight backend adapter over pyodbc for the SAP ODBC Driver for ABAP."""

    def __init__(self, conn: PyOdbcConnection) -> None:
        self._conn = conn

    def raw_sql(self, sql: str) -> Any:
        cursor = self._conn.cursor()
        cursor.execute(sql)
        return cursor

    def list_databases(self) -> list[str]:
        cursor = self._conn.cursor()
        try:
            rows = cursor.tables(catalog="", schema="%", table="", tableType="").fetchall()
            schemas = sorted({str(row.table_schem) for row in rows if getattr(row, "table_schem", None)})
            if schemas:
                return schemas
        except Exception:
            pass
        rows = cursor.tables().fetchall()
        return sorted({str(row.table_schem) for row in rows if getattr(row, "table_schem", None)})

    def list_tables(self, *, database: str | None = None) -> list[str]:
        cursor = self._conn.cursor()
        rows = cursor.tables(schema=database).fetchall() if database else cursor.tables().fetchall()
        return sorted({str(row.table_name) for row in rows if getattr(row, "table_name", None)})

    def list_columns(self, table_name: str, *, schema: str | None = None) -> list[dict[str, Any]]:
        cursor = self._conn.cursor()
        rows = cursor.columns(table=table_name, schema=schema).fetchall()
        columns: list[dict[str, Any]] = []
        for row in rows:
            col_name = getattr(row, "column_name", None)
            if not col_name:
                continue
            type_name = str(getattr(row, "type_name", None) or "UNKNOWN")
            nullable_val = getattr(row, "nullable", 1)
            remarks = getattr(row, "remarks", None)
            columns.append(
                {
                    "name": str(col_name),
                    "type": type_name,
                    "nullable": bool(nullable_val),
                    "description": str(remarks).strip() if remarks else None,
                }
            )
        return columns

    def disconnect(self) -> None:
        self._conn.close()


class AbapSqlDatabaseContext(DatabaseContext):
    """Database context for ABAP SQL."""

    def _quote(self, name: str) -> str:
        """Quote identifier using double quotes for ABAP SQL."""
        escaped_name = name.replace('"', '""')
        return f'"{escaped_name}"'

    def _cast_float(self, expr: str) -> str:
        return f"CAST({expr} AS DOUBLE)"

    def _stddev(self, expr: str) -> str:
        return f"STDDEV({expr})"

    def _load_columns(self) -> list[dict[str, Any]] | None:
        list_columns = getattr(self._conn, "list_columns", None)
        if not callable(list_columns):
            return self._load_base_columns()
        try:
            columns = list_columns(self._table_name, schema=self._schema)
            return cast(list[dict[str, Any]], columns) if isinstance(columns, list) else None
        except Exception:
            return None

    def row_count(self) -> int:
        if self._row_count_cache is not None:
            return self._row_count_cache
        try:
            row = self._conn.raw_sql(f"SELECT COUNT(*) FROM {self._qualified_table_sql()}").fetchone()  # type: ignore[union-attr]
            self._row_count_cache = int(row[0]) if row and row[0] is not None else 0
        except Exception:
            self._row_count_cache = 0
        return self._row_count_cache

    def _fetch_preview(self, limit: int = 10) -> list[dict[str, Any]]:
        safe_limit = max(0, int(limit))
        cursor = self._conn.raw_sql(f"SELECT * FROM {self._qualified_table_sql()} LIMIT {safe_limit}")  # type: ignore[union-attr]
        rows = cursor.fetchall()
        columns = [desc[0] for desc in cursor.description] if cursor.description else []
        out: list[dict[str, Any]] = []
        for row in rows:
            record = dict(zip(columns, row, strict=False))
            for key, value in record.items():
                if value is not None and not isinstance(value, (str, int, float, bool, list, dict)):
                    record[key] = str(value)
            out.append(self._prepare_preview_row(record))
        return out

    def _distinct_count_sql(self, col_sql: str) -> str:
        table_sql = self._qualified_table_sql()
        partition_filter = self._cached_partition_filter()
        where_clause = f"WHERE {partition_filter}" if partition_filter else ""
        return f"(SELECT COUNT(DISTINCT {col_sql}) FROM {table_sql} {where_clause})"

    def _build_top_values_query(self, col: dict) -> str:
        col_sql = self._quote(col["name"])
        table_sql = self._qualified_table_sql()
        partition_filter = self._cached_partition_filter()
        where_clause = f"WHERE {partition_filter}" if partition_filter else ""
        return f"""
            SELECT {col_sql} AS value, COUNT(*) AS cnt
            FROM {table_sql}
            {where_clause}
            GROUP BY {col_sql}
            ORDER BY cnt DESC, {col_sql} ASC
            LIMIT 10
        """.strip()


class AbapSqlConfig(DatabaseConfig):
    """ABAP SQL database configuration via ODBC.

    ABAP SQL is accessed via HTTP/HTTPS endpoints on SAP S/4HANA Cloud or on-premise systems.
    It requires the SAP-provided ODBC driver for ABAP.
    """

    type: Literal["abapsql"] = "abapsql"
    host: str | None = Field(
        default=None,
        description="SAP S/4HANA API host (optional when using destination_name or ABAPSQL_HOST env var)",
    )
    port: int = Field(default=443, description="Port (typically 443 for HTTPS or 80 for HTTP)")
    client: str = Field(default="100", description="SAP client number (e.g., '100')")
    user: str | None = Field(
        default=None,
        description="SAP username or alias (optional when using destination_name or env vars)",
    )
    password: str | None = Field(
        default=None,
        description="SAP password (optional when using destination_name or env vars)",
    )
    destination_name: str | None = Field(
        default=None,
        description="SAP BTP Destination name providing URL/host, User, and Password",
    )
    host_env: str = Field(
        default=DEFAULT_HOST_ENV,
        description="Environment variable for host (used for local testing)",
    )
    user_env: str = Field(
        default=DEFAULT_USER_ENV,
        description="Environment variable for username (used for local testing)",
    )
    password_env: str = Field(
        default=DEFAULT_PASSWORD_ENV,
        description="Environment variable for password (used for local testing)",
    )
    driver: str = Field(
        default_factory=_detect_abap_odbc_driver,
        description="Path to ABAP SQL ODBC driver library (e.g., ODBC_driver_for_ABAP.dylib)",
    )
    service_path: str = Field(
        default="/sap/bc/sql/sql1/sap/S_PRIVILEGED",
        description="ABAP SQL service path on the server",
    )
    language: str = Field(default="EN", description="SAP logon language (e.g., 'EN', 'DE')")
    crypto_library: str | None = Field(
        default=None,
        description="Path to SAP crypto library (libsapcrypto.dylib/.so) for encryption",
    )
    uid_type: str = Field(default="alias", description="User ID type ('alias' or other SAP uid types)")
    typemap: str = Field(
        default="semantic",
        description="Type mapping mode ('semantic' for semantic types, 'technical' for ABAP technical types)",
    )
    trust_all: bool = Field(
        default=False,
        description="Trust all SSL certificates (set to true for self-signed certificates)",
    )
    schema_name: str | None = Field(
        default=None, description="Default schema (optional, leave empty to discover all schemas)"
    )

    @model_validator(mode="after")
    def validate_credentials(self) -> "AbapSqlConfig":
        if self.user == "":
            raise ValueError("user and password are required for ABAP SQL connection")
        has_user = self.user is not None
        has_password = self.password is not None
        if has_user != has_password:
            raise ValueError("user and password must both be set when specified inline")
        return self

    def resolve_connection_params(self) -> tuple[str, str, str]:
        """Resolve (host, user, password) from inline config, local env vars, or SAP BTP Destination."""
        host = self.host or os.environ.get(self.host_env)
        user = self.user if self.user else os.environ.get(self.user_env)
        password = self.password if self.password is not None else os.environ.get(self.password_env)

        if self.destination_name and (not host or not user or password is None):
            dest_config = _fetch_btp_destination(self.destination_name)
            if not host:
                raw_url = dest_config.get("URL") or dest_config.get("Host")
                if raw_url:
                    host = _extract_host(str(raw_url))
            if not user and dest_config.get("User"):
                user = str(dest_config["User"])
            if password is None and dest_config.get("Password") is not None:
                password = str(dest_config["Password"])

        if not host:
            raise ValueError(
                f"ABAP SQL host not found. Set 'destination_name' (with BTP Destination URL), "
                f"set {self.host_env}, or provide inline host."
            )
        if not user or password is None:
            raise ValueError(
                f"ABAP SQL credentials not found. Set 'destination_name' (with BTP VCAP_SERVICES / DESTINATION_*), "
                f"set {self.user_env} and {self.password_env}, or provide inline user and password."
            )
        return host, user, password

    def resolve_credentials(self) -> tuple[str, str]:
        """Resolve (user, password) from inline config, local env vars, or SAP BTP Destination."""
        user = self.user if self.user else os.environ.get(self.user_env)
        password = self.password if self.password is not None else os.environ.get(self.password_env)
        if user and password is not None:
            return user, password

        if self.destination_name:
            dest_config = _fetch_btp_destination(self.destination_name)
            user = user or (str(dest_config["User"]) if dest_config.get("User") else None)
            if password is None and dest_config.get("Password") is not None:
                password = str(dest_config["Password"])
            if user and password is not None:
                return user, password
            raise ValueError(f"BTP Destination '{self.destination_name}' is missing 'User' or 'Password'")

        raise ValueError(
            f"ABAP SQL credentials not found. Set 'destination_name' (with BTP VCAP_SERVICES / DESTINATION_*), "
            f"set {self.user_env} and {self.password_env}, or provide inline user and password."
        )

    @classmethod
    def promptConfig(cls) -> "AbapSqlConfig":
        """Interactively prompt the user for ABAP SQL configuration."""
        name = ask_text("Connection name:", default="abapsql-prod") or "abapsql-prod"
        destination_name = ask_text(
            "SAP BTP Destination name (optional, leave empty to use env vars or inline config):"
        )
        host: str | None = None
        if not destination_name:
            host = (
                ask_text(
                    "SAP S/4HANA API host (leave empty to use ABAPSQL_HOST env var):",
                )
                or None
            )

        port_str = ask_text("Port:", default="443") or "443"
        if not port_str.isdigit():
            raise InitError("Port must be a valid integer.")

        client = ask_text("SAP Client:", default="100") or "100"
        user: str | None = None
        password: str | None = None
        if not destination_name:
            user = ask_text("Username (leave empty to use ABAPSQL_USER env var):") or None
            if user:
                password = ask_text("Password:", password=True, required_field=True)

        detected_driver = _detect_abap_odbc_driver()
        driver = (
            ask_text(
                "ODBC driver path (path to ODBC_driver_for_ABAP library):",
                default=detected_driver,
            )
            or detected_driver
        )

        service_path = (
            ask_text(
                "Service path:",
                default="/sap/bc/sql/sql1/sap/S_PRIVILEGED",
            )
            or "/sap/bc/sql/sql1/sap/S_PRIVILEGED"
        )

        language = ask_text("Logon language:", default="EN") or "EN"

        detected_crypto = _detect_sap_crypto_library(driver)
        crypto_library = (
            ask_text(
                "Crypto library path (optional, e.g., path to libsapcrypto.dylib):",
                default=detected_crypto or "",
            )
            or detected_crypto
        )

        schema_name = ask_text("Default schema (optional, leave empty to discover all):")

        trust_all_input = (
            ask_text(
                "Trust all SSL certificates (y/n):",
                default="n",
            )
            or "n"
        )
        trust_all = trust_all_input.lower() in ("y", "yes", "true", "1")

        return AbapSqlConfig(
            name=name,
            host=host,
            port=int(port_str),
            client=client,
            user=user,
            password=password,
            destination_name=destination_name or None,
            driver=driver,
            service_path=service_path,
            language=language,
            crypto_library=crypto_library or None,
            schema_name=schema_name or None,
            trust_all=trust_all,
        )

    def build_odbc_string(
        self,
        host: str | None = None,
        user: str | None = None,
        password: str | None = None,
    ) -> str:
        """Build the ODBC connection string for ABAP SQL.

        The ABAP SQL ODBC driver expects a specific format with:
        - Driver path (not a named driver)
        - HOST, PORT, CLIENT parameters
        - SERVICEPATH for the SQL endpoint
        - Optional CryptoLibrary for encryption
        - UidType and Typemap settings
        """
        if host is None or user is None or password is None:
            resolved_host, resolved_user, resolved_password = self.resolve_connection_params()
            host = host or resolved_host
            user = user or resolved_user
            password = password if password is not None else resolved_password

        parts = [
            f"Driver={_odbc_escape(self.driver)}",
            f"HOST={_odbc_escape(host)}",
            f"PORT={self.port}",
            f"CLIENT={_odbc_escape(self.client)}",
            f"UID={_odbc_escape(user)}",
            f"PWD={_odbc_escape(password)}",
            f"SERVICEPATH={_odbc_escape(self.service_path)}",
            f"LANGUAGE={_odbc_escape(self.language)}",
            f"UidType={_odbc_escape(self.uid_type)}",
            f"Typemap={_odbc_escape(self.typemap)}",
        ]

        if self.crypto_library:
            parts.append(f"CryptoLibrary={_odbc_escape(self.crypto_library)}")

        if self.trust_all:
            parts.append("TrustAll=true")

        return ";".join(parts)

    def connect(self) -> Any:
        """Create a pyodbc-backed ABAP SQL connection.

        Uses AbapSqlBackend instead of Ibis's MSSQLBackend because the SAP ODBC
        Driver for ABAP rejects T-SQL session statements such as ``SET DATEFIRST 1``.
        """
        from nao_core.deps import require_dependency

        require_dependency("pyodbc", "mssql", "to connect to abapsql databases")

        import pyodbc

        conn = pyodbc.connect(self.build_odbc_string())
        _register_date_converters(conn)
        return AbapSqlBackend(conn)

    def get_database_name(self) -> str:
        """Get the database name for ABAP SQL."""
        # ABAP SQL doesn't have a traditional database name concept
        # We use the client number as an identifier
        return f"ABAP_CLIENT_{self.client}"

    def get_schemas(self, conn: Any) -> list[str]:
        """Get list of non-system schemas."""
        if self.schema_name:
            return [self.schema_name]

        list_databases = getattr(conn, "list_databases", None)
        if list_databases:
            schemas = list_databases()
            return [s for s in schemas if s not in ABAP_SYSTEM_SCHEMAS]
        return []

    def create_context(self, conn: Any, schema: str, table_name: str) -> AbapSqlDatabaseContext:
        """Create a database context for ABAP SQL."""
        return AbapSqlDatabaseContext(conn, schema, table_name)

    def check_connection(self) -> tuple[bool, str]:
        """Test connectivity to ABAP SQL."""
        conn = None
        try:
            conn = self.connect()
            if self.schema_name:
                tables = conn.list_tables(database=self.schema_name)
                return (
                    True,
                    f"Connected successfully to ABAP client {self.client} "
                    f"({len(tables)} tables found in schema '{self.schema_name}')",
                )

            list_databases = getattr(conn, "list_databases", None)
            if list_databases:
                schemas = list_databases()
                schemas = [s for s in schemas if s not in ABAP_SYSTEM_SCHEMAS]
                return (
                    True,
                    f"Connected successfully to ABAP client {self.client} ({len(schemas)} schemas found)",
                )

            return True, f"Connected successfully to ABAP client {self.client}"
        except Exception as e:
            return False, f"Connection failed: {str(e)}"
        finally:
            if conn is not None:
                conn.disconnect()
