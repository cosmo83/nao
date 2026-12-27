//======================================================================
/// dbc2abap driver specific Types, Information Types,
/// Diagnostic Types, and Attributes
/// for more information about allowed ranges see
/// https://docs.microsoft.com/en-us/sql/odbc/reference/develop-app/driver-specific-data-types-descriptor-information-diagnostic?view=sql-server-ver15
//======================================================================

#ifndef DBC2ABAP_DRIVER_SPECIFIC_H
#define DBC2ABAP_DRIVER_SPECIFIC_H 1

#ifndef SAPTYPEB_H
#include <cstdint>
#include <cstddef>
#endif

#ifndef SQL_DRIVER_SQL_TYPE_BASE
#define SQL_DRIVER_SQL_TYPE_BASE 16384
#endif
#ifndef SQL_DRIVER_DESCRIPTOR_BASE
#define SQL_DRIVER_DESCRIPTOR_BASE (16384 + 1000)
#endif
#ifndef SQL_DRIVER_DIAGNOSTIC_BASE
#define SQL_DRIVER_DIAGNOSTIC_BASE (16384 + 2000)
#endif
#ifndef SQL_DRIVER_INFO_TYPE_BASE
#define SQL_DRIVER_INFO_TYPE_BASE (16384 + 3000)
#endif
#ifndef SQL_DRIVER_ENV_ATTR_BASE
#define SQL_DRIVER_ENV_ATTR_BASE (16384 + 4000)
#endif
#ifndef SQL_DRIVER_CONNECT_ATTR_BASE
#define SQL_DRIVER_CONNECT_ATTR_BASE (16384 + 5000)
#endif
#ifndef SQL_DRIVER_STATEMENT_ATTR_BASE
#define SQL_DRIVER_STATEMENT_ATTR_BASE (16384 + 6000)
#endif

/* ================================================================== */
/* driver specific environment attributes                             */
/* SQLINTEGER range 0x00004000 	0x00007FFF                            */
/* ================================================================== */

enum dbc2abapTraceLevel
{
  DBC2ABAP_TRACE_NONE    = 0, // trace off
  DBC2ABAP_TRACE_ERROR   = 1, // errors
  DBC2ABAP_TRACE_WARNING = 2, // errors + warnings
  DBC2ABAP_TRACE_INFO    = 3, // function calls no input/output data
  DBC2ABAP_TRACE_DEBUG   = 4, // full trace
};

/* -----------------------------------------------------------------  */
/* SQL_ATTR_SAP_VERSION_INFO:                                         */
/* A string value including kernel level and patch level information  */
/* of ODBC driver                                                     */
/* -----------------------------------------------------------------  */
#define SQL_ATTR_SAP_VERSION_INFO (SQL_DRIVER_ENV_ATTR_BASE + 2)

/* ================================================================== */
/* driver specific connection attributes                              */
/* SQLINTEGER range 0x00004000 	0x00007FFF                            */
/* ================================================================== */

/* -----------------------------------------------------------------  */
/* SQL_ATTR_TYPE_MAPPING:                                             */
/* An SQLUINTEGER value specifying the type mapping from DDIC to ODBC */
/* types performed by the driver. This attribute can only be set      */
/* before the connection is opened.                                   */
/*                                                                    */
/* possible values:                                                   */
/*                                                                    */
/* SQL_ATTR_MAPPING_NON_ABAP, SQL_ATTR_MAPPING_SEMANTIC:              */
/* type mapping is performed for an non ABAP application to make      */
/* DDIC types easily understandable.                                  */
/* E.g. DDIC_DATS -> SQL_DATE, DDIC_CURR shifted -> SQL_DECFLOAT      */
/* With this type mapping a virtual table created via SDA             */
/* will not have the same data types as the corresponding ABAP table. */
/*                                                                    */
/* SQL_ATTR_MAPPING_ABAP, SQL_ATTR_MAPPING_NATIVE:                    */
/* type mapping is performed for an ABAP application.                 */
/* e.g. DDIC_DATN -> SQL_WCHAR, DDIC_CURR unshifted -> SQL_NUMERIC    */
/* With this type mapping a virtual table created via SDA             */
/* will have the same data types as the corresponding ABAP table.     */
/* This type mapping may be used for replication purposes.            */
/*                                                                    */
/* SQL_ATTR_MAPPING_SEMANTIC_DATS_TIMS_AS_WCHAR:                      */
/* similar to type mapping SQL_ATTR_MAPPING_SEMANTIC                  */
/* except for DDIC types DDIC_DATS, DDIC_TIMS which are mapped to     */
/* SQL_WCHAR to allow save retrieval of DateTime Adverbs              */
/* stored in those data types.                                        */
/* -----------------------------------------------------------------  */
#define SQL_ATTR_TYPE_MAPPING                        (SQL_DRIVER_CONNECT_ATTR_BASE + 0)
#define SQL_ATTR_MAPPING_NON_ABAP                    0
#define SQL_ATTR_MAPPING_SEMANTIC                    0
#define SQL_ATTR_MAPPING_ABAP                        1
#define SQL_ATTR_MAPPING_NATIVE                      1
#define SQL_ATTR_MAPPING_SEMANTIC_DATS_TIMS_AS_WCHAR 2
/* -----------------------------------------------------------------  */
/* SQL_ATTR_SAP_BASIS_RELEASE (string)                                */
/* backend SAP basis release                                          */
/* -----------------------------------------------------------------  */
#define SQL_ATTR_SAP_BASIS_RELEASE (SQL_DRIVER_CONNECT_ATTR_BASE + 1)

/* -----------------------------------------------------------------  */
/* SQL_ATTR_SAP_BASIS_SP (SQLSMALLINT)                                */
/* backend SAP basis support package                                  */
/* -----------------------------------------------------------------  */
#define SQL_ATTR_SAP_BASIS_SP (SQL_DRIVER_CONNECT_ATTR_BASE + 2)

/* -----------------------------------------------------------------  */
/* SQL_ATTR_SAP_KERNEL_RELEASE (string)                               */
/* backend SAP kernel release                                         */
/* -----------------------------------------------------------------  */
#define SQL_ATTR_SAP_KERNEL_RELEASE (SQL_DRIVER_CONNECT_ATTR_BASE + 3)

/* -----------------------------------------------------------------  */
/* SQL_ATTR_SAP_KERNEL_PL (SQLSMALLINT)                               */
/* backend SAP kernel patch level                                     */
/* -----------------------------------------------------------------  */
#define SQL_ATTR_SAP_KERNEL_PL (SQL_DRIVER_CONNECT_ATTR_BASE + 4)

/* -----------------------------------------------------------------  */
/* SQL_ATTR_SAP_DBSL_RELEASE (string)                                 */
/* backend SAP kernel release                                         */
/* -----------------------------------------------------------------  */
#define SQL_ATTR_SAP_DBSL_RELEASE (SQL_DRIVER_CONNECT_ATTR_BASE + 5)

/* -----------------------------------------------------------------  */
/* SQL_ATTR_SAP_DBSL_PL (SQLSMALLINT)                                 */
/* backend SAP kernel patch level                                     */
/* -----------------------------------------------------------------  */
#define SQL_ATTR_SAP_DBSL_PL (SQL_DRIVER_CONNECT_ATTR_BASE + 6)

/* -----------------------------------------------------------------  */
/* SQL_ATTR_SAP_DB_RELEASE (string)                                   */
/* backend SAP kernel release                                         */
/* -----------------------------------------------------------------  */
#define SQL_ATTR_SAP_DB_RELEASE (SQL_DRIVER_CONNECT_ATTR_BASE + 7)

/* -----------------------------------------------------------------  */
/* SQL_ATTR_SAP_DB_CLIENT_RELEASE (string)                            */
/* backend SAP kernel release                                         */
/* -----------------------------------------------------------------  */
#define SQL_ATTR_SAP_DB_CLIENT_RELEASE (SQL_DRIVER_CONNECT_ATTR_BASE + 8)

/* -----------------------------------------------------------------  */
/* SQL_ATTR_PEM_CERTIFICATE (raw string)                              */
/* in memory certificate to allow connection with in memory PSE       */
/* The provided certificate string may contain both                   */
/* trust certificates and user certificates.                          */
/* -----------------------------------------------------------------  */
#define SQL_ATTR_PEM_CERTIFICATE (SQL_DRIVER_CONNECT_ATTR_BASE + 9)

/* -----------------------------------------------------------------  */
/* SQL_ATTR_LOAD_CRYPTO_LIB (string)                                  */
/* trigger load of the crypto lib from given path                     */
/* -----------------------------------------------------------------  */
#define SQL_ATTR_LOAD_CRYPTO_LIB (SQL_DRIVER_CONNECT_ATTR_BASE + 10)

/* -----------------------------------------------------------------  */
/* SQL_ATTR_TRACE_FLUSH:                                              */
/* An SQLUINTEGER value (SQL_TRUE or SQL_FALSE)                       */
/* If SQL_TRUE trace records are flushed immediately.                 */
/* Due to higher perf overhead this should be used only if needed.    */
/* -----------------------------------------------------------------  */
#define SQL_ATTR_TRACE_FLUSH (SQL_DRIVER_CONNECT_ATTR_BASE + 11)

/* -----------------------------------------------------------------  */
/* SQL_ATTR_TRACE_PATHNAME (string)                                   */
/* the path where trace files are written. If set, a connection       */
/* specific trace file name will be generated                         */
/* -----------------------------------------------------------------  */
#define SQL_ATTR_TRACE_PATHNAME (SQL_DRIVER_CONNECT_ATTR_BASE + 12)

/* -----------------------------------------------------------------  */
/* SQL_ATTR_EPP_PASSPORT (binary string)                              */
/* the EPP passport for the given connection                          */
/* -----------------------------------------------------------------  */
#define SQL_ATTR_EPP_PASSPORT (SQL_DRIVER_CONNECT_ATTR_BASE + 13)

/* -----------------------------------------------------------------  */
/* SQL_ATTR_EPP_FORWARD_ONLY                                          */
/* An SQLUINTEGER value (SQL_TRUE or SQL_FALSE (default))             */
/* In case of SQL_ATTR_EPP_FORWARD_ONLY=SQL_TRUE the EPP passport     */
/* will be passed untouched to the ABAP server. I.e. components like  */
/* the connection counter will not be touched by the RFC library      */
/* This attribute needs to be set before opening the connection       */
/* -----------------------------------------------------------------  */
#define SQL_ATTR_EPP_FORWARD_ONLY (SQL_DRIVER_CONNECT_ATTR_BASE + 14)

/* -----------------------------------------------------------------  */
/* SQL_ATTR_THROUGHPUT_MONITORING                                     */
/* An SQLUINTEGER value                                               */
/* Allows to activate, deactivate or reset RFC throughput monitoring  */
/* for the given connection. To set this attribute the connection     */
/* needs to be open.                                                  */
/* Default: SQL_ATTR_THROUGHPUT_MONITORING_OFF                        */
/* if throughput monitoring is active the following                   */
/* SQL_ATTR_THROUGHPUT* attributes can be used to retrieve monitoring */
/* data.                                                              */
/* -----------------------------------------------------------------  */
#define SQL_ATTR_THROUGHPUT_MONITORING       (SQL_DRIVER_CONNECT_ATTR_BASE + 15)
#define SQL_ATTR_THROUGHPUT_MONITORING_OFF   0
#define SQL_ATTR_THROUGHPUT_MONITORING_ON    1
#define SQL_ATTR_THROUGHPUT_MONITORING_RESET 2

/* -----------------------------------------------------------------  */
/* SQL_ATTR_THROUGHPUT_NUM_CALLS                                      */
/* An SQLUBIGINT value                                                */
/* Returns the number of RFC calls on the given connection            */
/* -----------------------------------------------------------------  */
#define SQL_ATTR_THROUGHPUT_NUM_CALLS (SQL_DRIVER_CONNECT_ATTR_BASE + 16)

/* -----------------------------------------------------------------  */
/* SQL_ATTR_THROUGHPUT_TOTAL_TIME                                     */
/* An SQLUBIGINT value                                                */
/* Returns the total time spend in RFC calls                          */
/* on the given connection in micro seconds                           */
/* -----------------------------------------------------------------  */
#define SQL_ATTR_THROUGHPUT_TOTAL_TIME (SQL_DRIVER_CONNECT_ATTR_BASE + 17)

/* -----------------------------------------------------------------  */
/* SQL_ATTR_THROUGHPUT_SERIAL_TIME                                    */
/* An SQLUBIGINT value                                                */
/* Returns the serialization time of RFC calls                        */
/* on the given connection in micro seconds                           */
/* -----------------------------------------------------------------  */
#define SQL_ATTR_THROUGHPUT_SERIAL_TIME (SQL_DRIVER_CONNECT_ATTR_BASE + 18)

/* -----------------------------------------------------------------  */
/* SQL_ATTR_THROUGHPUT_DESERIAL_TIME                                  */
/* An SQLUBIGINT value                                                */
/* Returns the deserialization time of RFC calls                      */
/* on the given connection in micro seconds                           */
/* -----------------------------------------------------------------  */
#define SQL_ATTR_THROUGHPUT_DESERIAL_TIME (SQL_DRIVER_CONNECT_ATTR_BASE + 19)

/* -----------------------------------------------------------------  */
/* SQL_ATTR_THROUGHPUT_SERVER_TIME                                    */
/* An SQLUBIGINT value                                                */
/* Returns the ABAP server time spend for RFC calls                   */
/* on the given connection in micro seconds                           */
/* -----------------------------------------------------------------  */
#define SQL_ATTR_THROUGHPUT_SERVER_TIME (SQL_DRIVER_CONNECT_ATTR_BASE + 20)

/* -----------------------------------------------------------------  */
/* SQL_ATTR_THROUGHPUT_NWWRITE_TIME                                   */
/* An SQLUBIGINT value                                                */
/* Returns the network write time spend for RFC calls                 */
/* on the given connection in micro seconds                           */
/* -----------------------------------------------------------------  */
#define SQL_ATTR_THROUGHPUT_NWWRITE_TIME (SQL_DRIVER_CONNECT_ATTR_BASE + 21)

/* -----------------------------------------------------------------  */
/* SQL_ATTR_THROUGHPUT_NWREAD_TIME                                    */
/* An SQLUBIGINT value                                                */
/* Returns the network read time spend for RFC calls                  */
/* on the given connection in micro seconds                           */
/* -----------------------------------------------------------------  */
#define SQL_ATTR_THROUGHPUT_NWREAD_TIME (SQL_DRIVER_CONNECT_ATTR_BASE + 22)

/* -----------------------------------------------------------------  */
/* SQL_ATTR_THROUGHPUT_SEND_BYTES                                     */
/* An SQLUBIGINT value                                                */
/* Returns the number of bytes sent for RFC calls                     */
/* on the given connection                                            */
/* -----------------------------------------------------------------  */
#define SQL_ATTR_THROUGHPUT_SEND_BYTES (SQL_DRIVER_CONNECT_ATTR_BASE + 23)

/* -----------------------------------------------------------------  */
/* SQL_ATTR_THROUGHPUT_RECEIVED_BYTES                                 */
/* An SQLUBIGINT value                                                */
/* Returns the number of bytes sent for RFC calls                     */
/* on the given connection                                            */
/* -----------------------------------------------------------------  */
#define SQL_ATTR_THROUGHPUT_RECEIVED_BYTES (SQL_DRIVER_CONNECT_ATTR_BASE + 24)

/* -----------------------------------------------------------------  */
/* SQL_ATTR_DECFLOAT_SQL_TYPE                                         */
/* An SQLSMALLINT value                                               */
/* Sets/Returns the SQL type used for decimal floating point data     */
/* on the given connection. Used by applications that can not handle  */
/* the driver specific SQL type SQL_DECFLOAT.                         */
/* Values:      SQL_DECFLOAT    (default; driver specific type)       */
/*              SQL_WVARCHAR    (values are returned as string)       */
/* -----------------------------------------------------------------  */
#define SQL_ATTR_DECFLOAT_SQL_DATATYPE (SQL_DRIVER_CONNECT_ATTR_BASE + 25)

/* -----------------------------------------------------------------  */
/* SQL_ATTR_SAP_BASIS_FEATURE_LEVEL                                   */
/* An SQLSMALLINT value                                               */
/* A comparable number based on the SAP BASIS release number, newer   */
/* versions return a strictly higher number than older versions.      */
/* -----------------------------------------------------------------  */
#define SQL_ATTR_SAP_BASIS_FEATURE_LEVEL (SQL_DRIVER_CONNECT_ATTR_BASE + 26)

/* ================================================================== */
/* driver specific statement attributes                               */
/* SQLINTEGER range 0x00004000 	0x00007FFF                            */
/* ================================================================== */

/* -----------------------------------------------------------------  */
/* SQL_ATTR_FETCH_BLOCK_SIZE:                                         */
/* An SQLUINTEGER value specifying the number of rows to be returned  */
/* by the server in one block when fetching a result set.             */
/* For large result sets that are completly fetched this may improve  */
/* performance. On the other hand this may require more memory on the */
/* ABAP application server and it will also take a longer time for    */
/* the ODBC application to receive the first block of data            */
/* A value of 0 is the default block size and the ABAP server decides */
/* automatically about the number of rows returned in one block       */
/* -----------------------------------------------------------------  */
#define SQL_ATTR_FETCH_BLOCK_SIZE (SQL_DRIVER_STATEMENT_ATTR_BASE + 0)

/* -----------------------------------------------------------------  */
/* SQL_ATTR_BLOCK_PREFETCH:                                           */
/* Activates or deactivates Block prefetch for a statement.           */
/* Allowed SQLUINTEGER values SQL_TRUE/SQL_FALSE                      */
/* -----------------------------------------------------------------  */
#define SQL_ATTR_BLOCK_PREFETCH (SQL_DRIVER_STATEMENT_ATTR_BASE + 1)

/* ================================================================== */
/* driver specific ODBC SQL types                                     */
/* ================================================================== */

/* -----------------------------------------------------------------  */
/* odbc DECFLOAT type for DECFLOAT16 and DECFLOAT34 data              */
/* definition is in sync with DB2 definition                          */
/* ------------------------------------------------------------------ */
#define SQL_DECFLOAT (-360)

/* ================================================================== */
/* driver specific descriptor fields                                  */
/* SQLINTEGER range 0x00004000 	0x00007FFF                            */
/* ================================================================== */

/* -----------------------------------------------------------------  */
/* SQL_DESC_DDIC_DATATYPE:                                            */
/* An SQLSMALLINT value containing the DDIC DATATYPE ID               */
/* -----------------------------------------------------------------  */
#define SQL_DESC_DDIC_DATATYPE (SQL_DRIVER_DESCRIPTOR_BASE + 0)

#endif
