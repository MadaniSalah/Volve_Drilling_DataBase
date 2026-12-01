"""
Build the Volve Drilling Database as a single DuckDB file from the Parquet distribution.

    pip install duckdb
    python tools/build_duckdb.py DB_Volve_Drilling volve_drilling.duckdb

Every table is checked against _manifest.json (row count, column names and types).
The build stops at the first difference.
"""
import argparse
import glob
import json
import os
import sys
import time

import duckdb

TYPES = {
    "string": "VARCHAR",
    "int": "INTEGER",
    "bigint": "BIGINT",
    "double": "DOUBLE",
    "float": "FLOAT",
    "boolean": "BOOLEAN",
    "date": "DATE",
    "timestamp": "TIMESTAMP",
    "smallint": "SMALLINT",
    "tinyint": "TINYINT",
}


def quote(name):
    return '"' + name.replace('"', '""') + '"'


def main():
    parser = argparse.ArgumentParser(description="Build volve_drilling.duckdb from the Parquet distribution.")
    parser.add_argument("data_dir", help="unzipped DB_Volve_Drilling folder")
    parser.add_argument("duckdb_file", help="database file to create")
    parser.add_argument("--memory-limit", default="4GB")
    parser.add_argument("--threads", type=int, default=2)
    args = parser.parse_args()

    with open(os.path.join(args.data_dir, "_manifest.json"), encoding="utf-8") as f:
        manifest = json.load(f)
    tables = manifest["tables"]

    if os.path.exists(args.duckdb_file):
        sys.exit(f"{args.duckdb_file} already exists")

    # Large tables spill to this folder when they exceed the memory limit.
    tmp_dir = os.path.join(os.path.dirname(os.path.abspath(args.duckdb_file)), "duckdb_tmp")
    con = duckdb.connect(args.duckdb_file, config={
        "memory_limit": args.memory_limit,
        "threads": args.threads,
        "temp_directory": tmp_dir,
        "preserve_insertion_order": False,
    })

    for schema in sorted({t["schema"] for t in tables}):
        con.execute(f"CREATE SCHEMA {quote(schema)}")

    start = time.time()
    for i, t in enumerate(tables, 1):
        schema, name = t["schema"], t["table"]
        target = f"{quote(schema)}.{quote(name)}"
        files = sorted(glob.glob(os.path.join(args.data_dir, schema, name, "*.parquet")))
        if not files:
            sys.exit(f"{schema}.{name}: no Parquet files found")

        select = ", ".join(f"CAST({quote(c['name'])} AS {TYPES[c['type']]}) AS {quote(c['name'])}"
                           for c in t["columns"])
        # One file at a time keeps memory use flat on the large log tables.
        for k, path in enumerate(files):
            source = path.replace("\\", "/")
            if k == 0:
                con.execute(f"CREATE TABLE {target} AS SELECT {select} FROM read_parquet('{source}')")
            else:
                con.execute(f"INSERT INTO {target} SELECT {select} FROM read_parquet('{source}')")

        if t.get("comment"):
            comment = t["comment"].replace("'", "''")
            con.execute(f"COMMENT ON TABLE {target} IS '{comment}'")

        rows = con.execute(f"SELECT count(*) FROM {target}").fetchone()[0]
        columns = con.execute(
            "SELECT column_name, data_type FROM information_schema.columns "
            "WHERE table_schema = ? AND table_name = ? ORDER BY ordinal_position", [schema, name]).fetchall()
        expected = [(c["name"], TYPES[c["type"]]) for c in t["columns"]]
        if rows != t["rows"] or columns != expected:
            con.close()
            sys.exit(f"{schema}.{name}: {rows:,} rows, expected {t['rows']:,}"
                     + ("" if columns == expected else "; columns differ from the manifest"))
        print(f"{i}/{len(tables)}  {schema}.{name}  {rows:,} rows  ({time.time() - start:,.0f} s)")

    con.execute("CHECKPOINT")
    con.close()

    size = os.path.getsize(args.duckdb_file)
    total = sum(t["rows"] for t in tables)
    print(f"\n{args.duckdb_file}: {len(tables)} tables, {total:,} rows, {size / 1e9:,.1f} GB")
    print(f"{tmp_dir} can be deleted.")


if __name__ == "__main__":
    main()
