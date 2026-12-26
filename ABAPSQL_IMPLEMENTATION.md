# ABAP SQL Database Support Implementation Summary

## Overview

ABAP SQL support has been added to the NAO CLI, enabling connectivity to SAP S/4HANA systems via the ABAP SQL ODBC driver.

## Files Created/Modified

### New Files

1. **`cli/nao_core/config/databases/abapsql.py`** - Main implementation
    - `AbapSqlConfig` class with all configuration fields
    - `AbapSqlDatabaseContext` for SQL dialect specifics
    - ODBC connection string builder
    - Interactive prompt configuration

2. **`cli/tests/nao_core/config/test_abapsql.py`** - Comprehensive test suite
    - Configuration validation tests
    - ODBC connection string building tests
    - Connection testing
    - Schema discovery tests

3. **`cli/nao_core/config/databases/ABAPSQL_README.md`** - User documentation
    - Setup instructions
    - Configuration examples
    - Troubleshooting guide
    - Comparison with SAP HANA SQL

### Modified Files

1. **`cli/nao_core/config/databases/__init__.py`**
    - Added `AbapSqlConfig` import
    - Registered in `AnyDatabaseConfig` union
    - Added to `DATABASE_CONFIG_CLASSES` mapping
    - Added to `__all__` exports

2. **`cli/nao_core/config/databases/base.py`**
    - Added `DatabaseType.ABAPSQL = "abapsql"` enum value
    - Added human-readable label "ABAP SQL (SAP HANA)"

## Key Features

### Configuration Parameters

Based on the ODBC configuration from `/opt/homebrew/etc/odbc.ini`:

```python
class AbapSqlConfig(DatabaseConfig):
    type: Literal["abapsql"] = "abapsql"
    host: str                              # e.g., my439979-api.s4hana.cloud.sap
    port: int = 443                        # HTTPS port (default)
    client: str = "100"                    # SAP client number
    user: str                              # SAP username
    password: str                          # SAP password
    driver: str                            # Path to ODBC_driver_for_ABAP library
    service_path: str = "/sap/bc/sql/sql1/sap/S_PRIVILEGED"
    language: str = "EN"                   # SAP logon language
    crypto_library: str | None = None      # Path to libsapcrypto library
    uid_type: str = "alias"
    typemap: str = "semantic"
    trust_all: bool = False                # Trust all SSL certificates
    schema_name: str | None = None
```

### ODBC Connection String

The implementation builds connection strings in this format:

```
Driver=/path/to/ODBC_driver_for_ABAP.dylib;
HOST=my439979-api.s4hana.cloud.sap;
PORT=443;
CLIENT=100;
UID=username;
PWD=password;
SERVICEPATH=/sap/bc/sql/sql1/sap/S_PRIVILEGED;
LANGUAGE=EN;
UidType=alias;
Typemap=semantic;
CryptoLibrary=/path/to/libsapcrypto.dylib;
TrustAll=true
```

### Design Decisions

1. **Driver Choice**: Uses MSSQL Ibis backend
    - ABAP SQL exposes a T-SQL compatible dialect via ODBC
    - Reuses existing MSSQL backend infrastructure
    - No new Ibis backend needed

2. **Driver Detection**: Auto-detects ABAP SQL ODBC driver
    - Checks common installation paths
    - Defaults to `~/ODBC_driver_for_ABAP/ODBC_driver_for_ABAP.dylib`

3. **System Schemas**: Filters out SAP system schemas
    - `INFORMATION_SCHEMA`, `SYS`, `SYSTEM`

4. **SQL Dialect**:
    - Double-quote identifier quoting: `"TABLE_NAME"`
    - `CAST(... AS DOUBLE)` for float conversion
    - `STDDEV()` for standard deviation
    - `SELECT TOP N` for limiting results

## Usage Examples

### YAML Configuration

```yaml
databases:
    - type: abapsql
      name: s4hana-prod
      host: my439979-api.s4hana.cloud.sap
      port: 443
      client: '100'
      user: YOUR_USERNAME
      password: YOUR_PASSWORD
      driver: /Users/phani/ODBC_driver_for_ABAP/ODBC_driver_for_ABAP.dylib
      service_path: /sap/bc/sql/sql1/sap/S_PRIVILEGED
      crypto_library: /Users/phani/ODBC_driver_for_ABAP/libsapcrypto.dylib
      trust_all: true
```

### Python API

```python
from nao_core.config.databases import AbapSqlConfig

config = AbapSqlConfig(
    name="s4hana",
    host="my439979-api.s4hana.cloud.sap",
    client="100",
    user="YOUR_USER",
    password="YOUR_PASSWORD",
    driver="/path/to/ODBC_driver_for_ABAP.dylib",
)

# Test connection
success, message = config.check_connection()

# Connect and query
conn = config.connect()
schemas = config.get_schemas(conn)
```

### Interactive Setup

```bash
nao init
# Select "ABAP SQL (SAP HANA)" from the database type list
```

## Testing

Run the test suite:

```bash
cd cli
uv run pytest tests/nao_core/config/test_abapsql.py -v
```

Tests cover:

- Configuration validation
- ODBC connection string building
- Driver detection
- Schema filtering
- Connection testing
- Context creation

## Differences from MSSQL Implementation

While based on the MSSQL implementation, ABAP SQL differs in:

1. **Connection Method**: HTTP/HTTPS instead of direct TCP
2. **Required Parameters**: Needs `client`, `service_path`, `language`
3. **Driver**: Custom ODBC driver instead of FreeTDS/ODBC Driver 18
4. **No SSH Tunnels**: Not applicable for HTTP-based connections
5. **No Multiple Auth Modes**: Only username/password authentication
6. **System Schemas**: Different set of schemas to filter

## Dependencies

The ABAP SQL driver requires:

- `pyodbc` - ODBC connectivity
- `ibis-framework[mssql]` - SQL query building
- SAP-provided ODBC driver for ABAP (external)
- SAP crypto library (optional, for encryption)

Install via:

```bash
pip install 'nao-core[mssql]'
```

## Future Enhancements

Possible improvements:

1. Support for SAP OAuth/Bearer token authentication
2. Connection pooling for better performance
3. ABAP-specific metadata extraction
4. CDS view annotations support
5. Better error messages for SAP-specific errors

## References

- Based on MSSQL implementation: `cli/nao_core/config/databases/mssql.py`
- ODBC configuration: `/opt/homebrew/etc/odbc.ini`
- Project docs: `cli/nao_core/config/databases/ABAPSQL_README.md`
