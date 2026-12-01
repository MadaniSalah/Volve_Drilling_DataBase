# Loading into SQL Server

Requirements: SQL Server 2016 or later, `sqlcmd`, Python 3 with `duckdb` (`pip install duckdb`).

The full database needs more than the 10 GB limit of SQL Server Express. To load everything except
the two WITSML log data tables, add
`--exclude witsml.log_data_time,witsml.log_data_depth` in step 1.

## Connection

The commands below connect to the local SQL Server with your Windows account.
If you log in with a SQL Server user, run this once in the same PowerShell window first
(`sqlcmd` then asks for the password):

```
$env:SQLCMDUSER = "your_user"
```

## 1. Prepare the load files

```
python tools/export_sql.py DB_Volve_Drilling export_sqlserver --target sqlserver
```

Run this on the SQL Server machine: `BULK INSERT` reads the data files from the server side.

## 2. Create the database

```
sqlcmd -S localhost -C -Q "CREATE DATABASE volve_drilling; ALTER DATABASE volve_drilling SET RECOVERY SIMPLE;"
```

## 3. Create the schemas and tables

```
sqlcmd -S localhost -C -d volve_drilling -i export_sqlserver\create_tables.sql
```

## 4. Load the data

```
sqlcmd -S localhost -C -d volve_drilling -i export_sqlserver\load.sql
```

## 5. Check the row counts

```
sqlcmd -S localhost -C -d volve_drilling -i export_sqlserver\check_counts.sql
```

No rows returned means every table holds its expected number of rows.

## About the data

* Table and column names are the same as in the source files, for example `SELECT * FROM witsml.wellbore`.
* Most values, including numbers and times, are stored as text, exactly as in the source files.
  Convert them in your queries when needed, for example `CAST(value AS FLOAT)`.
* An empty text value is loaded as NULL.
