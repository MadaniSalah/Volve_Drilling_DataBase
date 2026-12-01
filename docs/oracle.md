# Loading into Oracle

Requirements: Oracle Database 18c or later, SQL*Plus and SQL*Loader (`sqlplus`, `sqlldr`),
Python 3 with `duckdb` (`pip install duckdb`).

The full database needs more than the 12 GB limit of Oracle Database Free. To load everything except
the two WITSML log data tables, add
`--exclude witsml.log_data_time,witsml.log_data_depth` in step 1.

## Connection

The scripts connect with a user allowed to create users and tables (for example `system`).
Run this once in the same window first, with your own user, password and service:

PowerShell
```
$env:ORACLE_CONNECT = "system/your_password@localhost:1521/FREEPDB1"
```

Linux or macOS
```
export ORACLE_CONNECT="system/your_password@localhost:1521/FREEPDB1"
```

## 1. Prepare the load files

```
python tools/export_sql.py DB_Volve_Drilling export_oracle --target oracle
```

## 2. Create the schemas and tables

Each schema is created as an Oracle user without login.

```
"exit" | sqlplus -S $env:ORACLE_CONNECT "@export_oracle\create_tables.sql"
```

## 3. Load the data

Windows
```
export_oracle\load.bat
```

Linux or macOS
```
sh export_oracle/load.sh
```

## 4. Check the row counts

```
"exit" | sqlplus -S $env:ORACLE_CONNECT "@export_oracle\check_counts.sql"
```

`no rows selected` means every table holds its expected number of rows.

## About the data

* Schema, table and column names keep the source spelling in lower case, so they are written in
  double quotes: `SELECT * FROM "witsml"."wellbore"`.
* Most values, including numbers and times, are stored as text, exactly as in the source files.
  Convert them in your queries when needed, for example `TO_BINARY_DOUBLE("value")`.
* An empty text value is stored as NULL, as Oracle does for all empty text.
