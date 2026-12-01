# Volve Drilling Database

Drilling data of the Volve field (Norwegian North Sea, Equinor) organised as a single relational
database: Landmark EDM, COMPASS, daily drilling reports (DDR) and WITSML real time data, each kept
in its source structure.

**Data:** https://doi.org/10.5281/zenodo.24666486
**Catalogue:** `catalog/volve_drilling_catalog.html`

## Scope

**Planning and engineering (EDM, COMPASS):** wells and wellbores, planned trajectories and targets,
anticollision, casing and hole sections, BHA and component data, pore pressure, fracture gradient
and temperature profiles, WellPlan (torque and drag, hydraulics, cementing, surge and swab),
StressCheck and WELLCAT load cases, COMPASS survey and well reports.

**Operations (DDR, WITSML):** daily activities with time, depth and operation codes, equipment
failures, fluids, gas readings, lithology shows, bit and casing runs, surveys; WITSML BHA runs,
trajectories, tubulars, wellbore geometry, rig equipment, mud logs, and the time and depth logs.

## Quick start

Download `DB_Volve_Drilling.zip` from Zenodo and unzip it.

Query the Parquet files directly:

```sql
-- DuckDB
SELECT * FROM read_parquet('DB_Volve_Drilling/witsml/wellbore/*.parquet');
```

Build a single DuckDB database file with all schemas (about 30 GB):

```
pip install duckdb
python tools/build_duckdb.py DB_Volve_Drilling volve_drilling.duckdb
```

SQL Server and Oracle: see `docs/`.

## License

Volve data: Equinor Terms and Conditions for Use of License to Data for the Volve Data Village
(`Volve_Terms_and_Conditions.pdf`). The data may not be sold; Equinor and the former Volve license
partners must be credited.

Database structure and documentation: CC BY-NC 4.0 (`LICENSE`).

## Citation

Salah Madani (2026). *Volve Drilling Database* (Version 1.0). Zenodo.
https://doi.org/10.5281/zenodo.24666486

Data: Equinor and the former Volve license partners, Volve Data Village.
