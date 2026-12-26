# ABAP SQL Database Support

This module provides connectivity to SAP S/4HANA systems via ABAP SQL through ODBC.

## Overview

ABAP SQL is a SQL interface to access ABAP CDS views and database tables in SAP S/4HANA systems (Cloud and on-premise). Unlike SAP HANA SQL which connects directly to the HANA database layer, ABAP SQL connects through the ABAP application layer via HTTP/HTTPS endpoints.

## Prerequisites

### 1. ODBC Driver for ABAP

You need the SAP-provided ODBC driver for ABAP. This is typically distributed as:
- **macOS**: `ODBC_driver_for_ABAP.dylib`
- **Linux**: `ODBC_driver_for_ABAP.so`
- **Windows**: `ODBC_driver_for_ABAP.dll`

Download and install the driver from SAP. Common installation locations:
- `~/ODBC_driver_for_ABAP/`
- `/usr/local/lib/`

### 2. SAP Crypto Library (Optional but Recommended)

For encrypted connections, you also need:
- **macOS**: `libsapcrypto.dylib`
- **Linux**: `libsapcrypto.so`

This is usually provided alongside the ODBC driver.

### 3. Python Dependencies

The ABAP SQL driver uses the same dependencies as MSSQL:
```bash
pip install 'nao-core[mssql]'  # or nao-core[all]
```

This installs:
- `pyodbc` - for ODBC connectivity
- `ibis-framework[mssql]` - for SQL query building

## Configuration

### ODBC Configuration Example

Here's an example `/opt/homebrew/etc/odbc.ini` or `~/.odbc.ini` entry:

```ini
[S4_ABAP_SQL]
Driver=/Users/phani/ODBC_driver_for_ABAP/ODBC_driver_for_ABAP.dylib
HOST=my439979-api.s4hana.cloud.sap
PORT=443
CLIENT=100
LANGUAGE=EN
SERVICEPATH=/sap/bc/sql/sql1/sap/S_PRIVILEGED
CryptoLibrary=/Users/phani/ODBC_driver_for_ABAP/libsapcrypto.dylib
UidType=alias
Typemap=semantic
TrustAll=true
```

### NAO Configuration

Add to your `nao.yaml`:

```yaml
databases:
  - type: abapsql
    name: s4hana-prod
    host: my439979-api.s4hana.cloud.sap
    port: 443
    client: "100"
    user: YOUR_USERNAME
    password: YOUR_PASSWORD
    driver: /Users/phani/ODBC_driver_for_ABAP/ODBC_driver_for_ABAP.dylib
    service_path: /sap/bc/sql/sql1/sap/S_PRIVILEGED
    language: EN
    crypto_library: /Users/phani/ODBC_driver_for_ABAP/libsapcrypto.dylib
    trust_all: true
    schema_name: null  # Leave empty to discover all schemas
```

### Configuration Parameters

| Parameter | Required | Default | Description |
|-----------|----------|---------|-------------|
| `type` | Yes | - | Must be `"abapsql"` |
| `name` | Yes | - | Friendly connection name |
| `host` | Yes | - | SAP S/4HANA API hostname (e.g., `myXXXXXX-api.s4hana.cloud.sap`) |
| `port` | No | `443` | Port number (typically 443 for HTTPS or 80 for HTTP) |
| `client` | No | `"100"` | SAP client number |
| `user` | Yes | - | SAP username or alias |
| `password` | Yes | - | SAP password |
| `driver` | No | Auto-detected | Full path to ODBC driver library |
| `service_path` | No | `/sap/bc/sql/sql1/sap/S_PRIVILEGED` | ABAP SQL service endpoint |
| `language` | No | `"EN"` | SAP logon language (EN, DE, etc.) |
| `crypto_library` | No | - | Path to SAP crypto library for encryption |
| `uid_type` | No | `"alias"` | User ID type |
| `typemap` | No | `"semantic"` | Type mapping (`semantic` or `technical`) |
| `trust_all` | No | `false` | Trust all SSL certificates (use for self-signed certs) |
| `schema_name` | No | - | Default schema (leave empty to discover all) |

### Interactive Setup

You can also configure ABAP SQL interactively:

```bash
nao init
# Select "ABAP SQL (SAP HANA)" from the database type list
# Follow the prompts
```

## Connection String Format

The module builds an ODBC connection string with this format:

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

## Differences from SAP HANA SQL

| Feature | ABAP SQL | SAP HANA SQL |
|---------|----------|--------------|
| **Connection** | HTTP/HTTPS via ABAP layer | Direct TCP to HANA DB |
| **Driver** | Custom ODBC driver for ABAP | HDBODBC (Hana ODBC driver) |
| **Port** | 443 (HTTPS) or 80 (HTTP) | 3XX15 (SQL port) |
| **Service Path** | Required (`/sap/bc/sql/...`) | Not applicable |
| **Client** | Required (SAP client number) | Not applicable |
| **Access** | ABAP CDS views, database tables via ABAP authorization | Direct HANA database access |
| **Authorization** | ABAP authorization objects | Database-level authorization |

## Troubleshooting

### Driver Not Found

If you see "Driver not found" errors:
1. Verify the driver file exists at the specified path
2. Check file permissions (should be readable)
3. On macOS, you may need to allow the library in System Preferences > Security & Privacy

### Connection Refused

If connections fail:
1. Verify the hostname is correct (should end in `.s4hana.cloud.sap` for cloud systems)
2. Check that port 443 (HTTPS) is accessible
3. Verify the service path is correct (`/sap/bc/sql/sql1/sap/S_PRIVILEGED` is standard)
4. Ensure your SAP user has the necessary authorization for ABAP SQL access

### SSL/TLS Errors

If you encounter SSL certificate errors:
1. Set `trust_all: true` to bypass certificate validation (for development/testing)
2. Or provide the correct `crypto_library` path for proper SSL handling

### Type Mapping Issues

If you see unexpected data types:
- Use `typemap: semantic` for business-friendly types (default)
- Use `typemap: technical` for ABAP technical types if needed

## Testing the Connection

```bash
# Test the connection
nao check-connection abapsql-connection-name

# Or in Python
from nao_core.config.databases import AbapSqlConfig

config = AbapSqlConfig(
    name="test",
    host="my439979-api.s4hana.cloud.sap",
    client="100",
    user="YOUR_USER",
    password="YOUR_PASSWORD",
    driver="/path/to/ODBC_driver_for_ABAP.dylib",
)

success, message = config.check_connection()
print(message)
```

## Implementation Details

- **Backend**: Uses `ibis.backends.mssql` with the ABAP SQL ODBC driver
- **SQL Dialect**: Compatible with T-SQL dialect exposed by ABAP SQL
- **Quoting**: Uses double quotes (`"`) for identifiers
- **System Schemas**: Filters out `INFORMATION_SCHEMA`, `SYS`, `SYSTEM`

## Related Files

- `abapsql.py` - Main implementation
- `test_abapsql.py` - Unit tests
- `base.py` - Base database configuration (includes `DatabaseType.ABAPSQL`)
- `__init__.py` - Database registry (includes `AbapSqlConfig`)

## References

- [SAP ABAP SQL Documentation](https://help.sap.com/docs/ABAP_PLATFORM)
- [SAP S/4HANA Cloud API](https://api.sap.com/)
