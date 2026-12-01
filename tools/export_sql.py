"""
Prepare the Volve Drilling Database for loading into SQL Server or Oracle.

    python tools/export_sql.py DB_Volve_Drilling export_sqlserver --target sqlserver
    python tools/export_sql.py DB_Volve_Drilling export_oracle --target oracle

Output folder:
    data/<schema>.<table>.dat   one data file per table
    create_tables.sql           schemas and tables
    load.sql                    SQL Server: BULK INSERT of every table
    load.bat, load.sh           Oracle: SQL*Loader of every table (control files in data/)
    check_counts.sql            row count of every table against the expected count

Data files use the ASCII unit separator (0x1F) between fields and the record separator (0x1E)
between rows, so text containing commas, quotes or line breaks loads unchanged. Empty fields load
as NULL. Text column sizes are taken from the longest value in each column.

Use --exclude to leave out tables, for example the two WITSML log data tables:
    --exclude witsml.log_data_time,witsml.log_data_depth
"""
import argparse
import glob
import json
import os
import sys

import duckdb

FIELD_SEP = "\x1f"
ROW_SEP = "\x1e"
ORACLE_VARCHAR_MAX = 4000  # bytes, Oracle default MAX_STRING_SIZE
SQLSERVER_NVARCHAR_MAX = 4000  # longest NVARCHAR(n), above this NVARCHAR(MAX)


def sqlserver_name(*parts):
    return ".".join("[" + p.replace("]", "]]") + "]" for p in parts)


def oracle_name(*parts):
    return ".".join('"' + p.replace('"', '""') + '"' for p in parts)


def sqlserver_type(col_type, nbytes):
    # UTF-8 byte length is never below the UTF-16 length SQL Server counts, so it is a safe size.
    if col_type == "string":
        return "NVARCHAR(MAX)" if nbytes > SQLSERVER_NVARCHAR_MAX else f"NVARCHAR({max(nbytes, 1)})"
    return {"int": "INT", "bigint": "BIGINT", "double": "FLOAT", "float": "REAL", "boolean": "BIT",
            "date": "DATE", "timestamp": "DATETIME2", "smallint": "SMALLINT", "tinyint": "TINYINT"}[col_type]


def oracle_type(col_type, chars, nbytes):
    if col_type == "string":
        return "CLOB" if nbytes > ORACLE_VARCHAR_MAX else f"VARCHAR2({max(chars, 1)} CHAR)"
    return {"int": "NUMBER(10)", "bigint": "NUMBER(19)", "double": "BINARY_DOUBLE", "float": "BINARY_FLOAT",
            "boolean": "NUMBER(1)", "date": "DATE", "timestamp": "TIMESTAMP", "smallint": "NUMBER(5)",
            "tinyint": "NUMBER(3)"}[col_type]


def profile(con, source, columns):
    """Longest value (characters and bytes) of each text column, and a check for the separators."""
    text = [c["name"] for c in columns if c["type"] == "string"]
    if not text:
        return {}
    parts = []
    for name in text:
        q = '"' + name.replace('"', '""') + '"'
        parts += [f"coalesce(max(length({q})), 0)", f"coalesce(max(strlen({q})), 0)",
                  f"count(*) FILTER (WHERE contains({q}, chr(31)) OR contains({q}, chr(30)))"]
    row = con.execute(f"SELECT {', '.join(parts)} FROM read_parquet({source})").fetchone()
    result = {}
    for i, name in enumerate(text):
        chars, nbytes, bad = row[3 * i: 3 * i + 3]
        if bad:
            sys.exit(f"column {name}: {bad} value(s) contain the separator characters 0x1E or 0x1F")
        result[name] = (chars, nbytes)
    return result


def main():
    parser = argparse.ArgumentParser(description="Prepare the Volve Drilling Database for SQL Server or Oracle.")
    parser.add_argument("data_dir", help="unzipped DB_Volve_Drilling folder")
    parser.add_argument("out_dir", help="output folder")
    parser.add_argument("--target", required=True, choices=["sqlserver", "oracle"])
    parser.add_argument("--exclude", default="", help="comma separated schema.table names to leave out")
    parser.add_argument("--memory-limit", default="4GB")
    args = parser.parse_args()

    with open(os.path.join(args.data_dir, "_manifest.json"), encoding="utf-8") as f:
        manifest = json.load(f)
    exclude = {x.strip() for x in args.exclude.split(",") if x.strip()}
    unknown = exclude - {f"{t['schema']}.{t['table']}" for t in manifest["tables"]}
    if unknown:
        sys.exit(f"unknown table(s) in --exclude: {', '.join(sorted(unknown))}")
    tables = [t for t in manifest["tables"] if f"{t['schema']}.{t['table']}" not in exclude]

    out_dir = os.path.abspath(args.out_dir)
    data_dir = os.path.join(out_dir, "data")
    os.makedirs(data_dir, exist_ok=True)
    con = duckdb.connect(config={"memory_limit": args.memory_limit, "preserve_insertion_order": False})

    create, load, checks = [], [], []
    schemas = sorted({t["schema"] for t in tables})
    if args.target == "sqlserver":
        for s in schemas:
            create.append(f"IF SCHEMA_ID(N'{s}') IS NULL EXEC(N'CREATE SCHEMA {sqlserver_name(s)}');")
        create.append("GO")
    else:
        for s in schemas:
            create.append(f"CREATE USER {oracle_name(s)} NO AUTHENTICATION QUOTA UNLIMITED ON USERS;")

    for i, t in enumerate(tables, 1):
        s, name = t["schema"], t["table"]
        files = sorted(glob.glob(os.path.join(args.data_dir, s, name, "*.parquet")))
        if not files:
            sys.exit(f"{s}.{name}: no Parquet files found")
        source = "[" + ", ".join("'" + f.replace("\\", "/") + "'" for f in files) + "]"
        sizes = profile(con, source, t["columns"])

        dat = os.path.join(data_dir, f"{s}.{name}.dat")
        cols = ", ".join('"' + c["name"].replace('"', '""') + '"' for c in t["columns"])
        con.execute(f"COPY (SELECT {cols} FROM read_parquet({source})) TO '{dat.replace(chr(92), '/')}' "
                    f"(FORMAT csv, DELIMITER '{FIELD_SEP}', NEW_LINE '{ROW_SEP}', QUOTE '', ESCAPE '', "
                    f"HEADER false, NULLSTR '')")

        if args.target == "sqlserver":
            body = ",\n".join(f"    {sqlserver_name(c['name'])} "
                              f"{sqlserver_type(c['type'], sizes.get(c['name'], (0, 0))[1])}"
                              for c in t["columns"])
            create.append(f"CREATE TABLE {sqlserver_name(s, name)} (\n{body}\n);")
            load.append(f"BULK INSERT {sqlserver_name(s, name)} FROM '{dat}'\n"
                        f"WITH (CODEPAGE = '65001', FIELDTERMINATOR = '0x1f', ROWTERMINATOR = '0x1e', "
                        f"KEEPNULLS, TABLOCK, BATCHSIZE = 1000000);")
            checks.append(f"SELECT N'{s}.{name}' AS table_name, {t['rows']} AS expected, "
                          f"COUNT_BIG(*) AS loaded FROM {sqlserver_name(s, name)}")
        else:
            body = ",\n".join(f"    {oracle_name(c['name'])} "
                              f"{oracle_type(c['type'], *sizes.get(c['name'], (0, 0)))}"
                              for c in t["columns"])
            create.append(f"CREATE TABLE {oracle_name(s, name)} (\n{body}\n);")
            fields = ",\n".join(f"    {oracle_name(c['name'])} CHAR({max(sizes.get(c['name'], (0, 0))[1], 255)})"
                                for c in t["columns"])
            ctl = os.path.join(data_dir, f"{s}.{name}.ctl")
            with open(ctl, "w", encoding="utf-8", newline="\n") as f:
                f.write(f"LOAD DATA\nCHARACTERSET AL32UTF8\nINFILE '{dat}' \"str X'1E'\"\nAPPEND\n"
                        f"PRESERVE BLANKS\nINTO TABLE {oracle_name(s, name)}\nFIELDS TERMINATED BY X'1F'\nTRAILING NULLCOLS\n"
                        f"(\n{fields}\n)\n")
            load.append(f'control="{ctl}" log="{ctl[:-4]}.log" bad="{ctl[:-4]}.bad" direct=true errors=0')
            checks.append(f"SELECT '{s}.{name}' AS table_name, {t['rows']} AS expected, "
                          f"COUNT(*) AS loaded FROM {oracle_name(s, name)}")
        print(f"{i}/{len(tables)}  {s}.{name}  {t['rows']:,} rows")

    check_sql = "\nUNION ALL\n".join(checks)
    with open(os.path.join(out_dir, "create_tables.sql"), "w", encoding="utf-8") as f:
        f.write("\n\n".join(create) + "\n")
    if args.target == "sqlserver":
        with open(os.path.join(out_dir, "load.sql"), "w", encoding="utf-8") as f:
            f.write("\n\n".join(load) + "\n")
        with open(os.path.join(out_dir, "check_counts.sql"), "w", encoding="utf-8") as f:
            f.write(f"SELECT table_name, expected, loaded FROM (\n{check_sql}\n) c\nWHERE expected <> loaded;\n")
    else:
        with open(os.path.join(out_dir, "load.bat"), "w", encoding="utf-8", newline="\r\n") as f:
            f.write("@echo off\nset NLS_LANG=AMERICAN_AMERICA.AL32UTF8\n"
                    'if "%ORACLE_CONNECT%"=="" (echo Set ORACLE_CONNECT first & exit /b 1)\n'
                    + "\n".join(f"sqlldr userid=%ORACLE_CONNECT% {x} || exit /b 1" for x in load)
                    + "\necho Load finished\n")
        with open(os.path.join(out_dir, "load.sh"), "w", encoding="utf-8", newline="\n") as f:
            f.write("#!/bin/sh\nset -e\nexport NLS_LANG=AMERICAN_AMERICA.AL32UTF8\n"
                    ': "${ORACLE_CONNECT:?Set ORACLE_CONNECT first}"\n'
                    + "\n".join(f'sqlldr userid="$ORACLE_CONNECT" {x}' for x in load)
                    + "\necho Load finished\n")
        with open(os.path.join(out_dir, "check_counts.sql"), "w", encoding="utf-8") as f:
            f.write(f"SELECT table_name, expected, loaded FROM (\n{check_sql}\n)\nWHERE expected <> loaded;\n")
    print(f"\nOutput in {out_dir}")


if __name__ == "__main__":
    main()
