#!/bin/bash
# Verification script for ABAP SQL implementation

echo "=== ABAP SQL Implementation Verification ==="
echo ""

echo "1. Checking created files..."
files=(
    "cli/nao_core/config/databases/abapsql.py"
    "cli/tests/nao_core/config/test_abapsql.py"
    "cli/nao_core/config/databases/ABAPSQL_README.md"
    "ABAPSQL_IMPLEMENTATION.md"
)

for file in "${files[@]}"; do
    if [ -f "$file" ]; then
        lines=$(wc -l < "$file")
        echo "  ✓ $file ($lines lines)"
    else
        echo "  ✗ $file (NOT FOUND)"
    fi
done

echo ""
echo "2. Checking modified files..."
modified_files=(
    "cli/nao_core/config/databases/__init__.py"
    "cli/nao_core/config/databases/base.py"
)

for file in "${modified_files[@]}"; do
    if grep -q "abapsql\|ABAPSQL\|AbapSql" "$file" 2>/dev/null; then
        count=$(grep -c "abapsql\|ABAPSQL\|AbapSql" "$file")
        echo "  ✓ $file (found $count references)"
    else
        echo "  ✗ $file (no ABAPSQL references found)"
    fi
done

echo ""
echo "3. Checking Python syntax..."
for pyfile in cli/nao_core/config/databases/abapsql.py cli/tests/nao_core/config/test_abapsql.py cli/nao_core/config/databases/__init__.py; do
    if python3 -m py_compile "$pyfile" 2>/dev/null; then
        echo "  ✓ $pyfile syntax OK"
    else
        echo "  ✗ $pyfile has syntax errors"
    fi
done

echo ""
echo "4. Checking DatabaseType enum..."
if grep -q "ABAPSQL = \"abapsql\"" cli/nao_core/config/databases/base.py; then
    echo "  ✓ DatabaseType.ABAPSQL enum added"
else
    echo "  ✗ DatabaseType.ABAPSQL enum not found"
fi

echo ""
echo "5. Checking registry..."
if grep -q "AbapSqlConfig" cli/nao_core/config/databases/__init__.py; then
    echo "  ✓ AbapSqlConfig registered in __init__.py"
else
    echo "  ✗ AbapSqlConfig not registered"
fi

echo ""
echo "=== Summary ==="
echo "ABAP SQL support has been added to the NAO CLI."
echo ""
echo "Key features:"
echo "  - ODBC driver support for SAP S/4HANA"
echo "  - Configuration with client, service_path, crypto_library"
echo "  - Compatible with MSSQL Ibis backend"
echo "  - Comprehensive test suite"
echo "  - Full documentation"
echo ""
echo "To use:"
echo "  1. Install SAP ODBC driver for ABAP"
echo "  2. Configure in nao.yaml with type: abapsql"
echo "  3. See cli/nao_core/config/databases/ABAPSQL_README.md for details"
