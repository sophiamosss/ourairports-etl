# OurAirports ETL Pipeline

A containerized ETL pipeline that counts **open airports by country** using public data from [OurAirports](https://ourairports.com/data/).

It reads two CSV files, the airport list and the country list. It cleans and joins them, then writes a per-country summary to a CSV file in a folder mounted from your computer. If database settings are provided, it also loads the summary into a MariaDB (MySQL-compatible) database. Every run prints metrics: records read, rejected and written, plus elapsed time.

## Architecture

![Architecture diagram](assets/architecture.svg)

| Stage | Function | What it does |
|---|---|---|
| Extract | `extract()` | Reads `airports.csv` and `countries.csv` into pandas DataFrames. It keeps the code `NA` (Namibia, North America) as text instead of letting pandas read it as a missing value. |
| Transform | `transform()` | Drops duplicate airport ids, rejects airports with a missing or unknown country code, excludes closed airports, joins airports to countries on the country code, and counts airports per country. |
| Load | `load()` / `load_to_database()` | Writes `output/airport_summary.csv`. If `DB_HOST` is set, it also replaces the `airport_summary` table in the database. |

All code is in [src/ourairports_etl/pipeline.py](src/ourairports_etl/pipeline.py). `run_pipeline()` runs the three stages in order and prints the run metrics.

## Data source

- **Source:** [OurAirports open data](https://ourairports.com/data/): [airports.csv](https://davidmegginson.github.io/ourairports-data/airports.csv) and [countries.csv](https://davidmegginson.github.io/ourairports-data/countries.csv).
- **Licence:** public domain (see the OurAirports data page).
- **Sample in this repo:** the full files are large and change daily, so the pipeline runs on a small fixed sample in [data/](data/). The `id`, `ident`, `name`, `type` and `iso_country` columns were kept.
  - `data/airports.csv`: 20 real airport rows from the US, Canada and the UK. The sample deliberately includes rows the pipeline should reject:
    - 3 closed airports
    - 1 exact duplicate row (`6523`, Total RF Heliport)
    - 1 row with an invalid id and a missing country code
  - `data/countries.csv`: 3 countries (CA, GB, US).

## Requirements

- [Docker](https://docs.docker.com/get-docker/). Nothing else needs to be installed on the host.
- Docker Compose (included with Docker Desktop and Rancher Desktop), only for the optional database run.

## Build

```bash
docker build -t ourairports-etl .
```

## Run the pipeline (one command)

Run from the repository root:

```bash
docker run --rm -v "$PWD/output:/app/output" ourairports-etl
```

The sample data is built into the image. The `-v` flag mounts the host's `output/` folder at `/app/output`, so the result stays on your computer after the container exits.

To run on other input files, mount your own `data/` folder as well:

```bash
docker run --rm -v "$PWD/data:/app/data:ro" -v "$PWD/output:/app/output" ourairports-etl
```

### Expected result

Output file: **`output/airport_summary.csv`** on the host. A reference copy is in [expected/airport_summary.csv](expected/airport_summary.csv).

```csv
iso_country,country_name,continent,airport_count
CA,Canada,NA,5
GB,United Kingdom,EU,5
US,United States,NA,5
```

Terminal output (the elapsed time will vary):

```
ETL Run Metrics
----------------------------
Airport records read: 20
Country records read: 3
Airport records rejected: 5
Airport records accepted: 15
Summary records written: 3
Elapsed time: 0.0073 seconds
Output saved to: output/airport_summary.csv
Database load: skipped (DB_HOST not set)
```

## Run the tests

```bash
docker run --rm ourairports-etl pytest -v
```

pytest reports each test as PASSED or FAILED and exits with a non-zero status if any test fails. The tests are in [tests/test_pipeline.py](tests/test_pipeline.py):

| Required case | Test | What it checks |
|---|---|---|
| Extraction | `test_extract_reads_expected_records_and_fields` | The sample gives 20 airport rows and 3 country rows with the expected columns, and `NA` stays as text. |
| Transformation | `test_transform_dedupes_filters_closed_and_counts` | Duplicates are counted once, closed airports are excluded, and per-country counts are exact. |
| Invalid or missing data | `test_transform_rejects_missing_or_unknown_country_code` | Rows with a blank or unknown country code are rejected. |
| Loading | `test_load_writes_csv_with_expected_fields_and_values` | The saved CSV has the expected columns and values. |
| Complete pipeline | `test_complete_pipeline_matches_expected_output` | Running the whole pipeline on `data/` produces exactly `expected/airport_summary.csv`. |
| Database load (extra) | `test_load_to_database_writes_expected_rows` | The summary written to a database table reads back unchanged (uses SQLite, so no server is needed). |
| Configuration (extra) | `test_get_database_url_reads_credentials_from_environment` | Database credentials come from environment variables, and the database load is skipped when `DB_HOST` is unset. |

## Optional: also load into a database

[compose.yaml](compose.yaml) starts a MariaDB 11.4 container (MySQL-compatible; it was chosen because it needs less memory than MySQL 8) and then runs the pipeline against it.

```bash
cp .env.example .env        # then change the passwords in .env
docker compose run --rm --build etl
```

The first run takes about 15–60 seconds while MariaDB starts up. The run ends with `Database rows written: 3 (table 'airport_summary')`. The CSV is still written to `output/` as well.

To check the table:

```bash
docker compose exec db mariadb -u etl_user -p airports -e "SELECT * FROM airport_summary;"
```

The data is kept in the Docker volume `db_data`. To stop the database, run `docker compose down`. Adding `-v` (`docker compose down -v`) also deletes the stored data.

## Optional: run the published image without building

Each version tag (for example `v1.0.0`) triggers [.github/workflows/publish.yml](.github/workflows/publish.yml). The workflow runs the tests, then publishes a multi-architecture image (amd64 and arm64) to the GitHub Container Registry:

```bash
docker run --rm -v "$PWD/output:/app/output" ghcr.io/sophiamosss/ourairports-etl:1.0.0
docker run --rm ghcr.io/sophiamosss/ourairports-etl:1.0.0 pytest -v
```

## Configuration

No configuration is needed for the standard run. All settings are optional environment variables:

| Variable | Default | Purpose |
|---|---|---|
| `AIRPORTS_PATH` | `data/airports.csv` | Input airports file (inside the container) |
| `COUNTRIES_PATH` | `data/countries.csv` | Input countries file |
| `OUTPUT_PATH` | `output/airport_summary.csv` | Output CSV path |
| `DB_HOST` | *(unset)* | Database host. If unset, the database load is skipped. |
| `DB_PORT` | `3306` | Database port |
| `DB_USER`, `DB_PASSWORD`, `DB_NAME` | *(none)* | Database credentials, read from `.env` by Docker Compose |
| `DB_ROOT_PASSWORD` | *(none)* | Root password for the MariaDB container (Compose only) |

See [.env.example](.env.example). The real `.env` file is excluded from git.

## Project structure

```
.
├── assets/architecture.svg       # architecture diagram
├── data/                         # fixed sample input (airports.csv, countries.csv)
├── expected/airport_summary.csv  # reference output for the sample
├── output/                       # pipeline writes here (mounted from the host)
├── src/ourairports_etl/
│   ├── pipeline.py               # extract, transform, load, run_pipeline
│   └── __main__.py               # python -m ourairports_etl
├── tests/test_pipeline.py        # automated tests (pytest)
├── Dockerfile
├── compose.yaml                  # optional MariaDB + pipeline
├── .env.example
├── pyproject.toml, uv.lock       # dependencies (managed with uv)
└── .github/workflows/publish.yml # publishes the image to GHCR on version tags
```

## Credits

- **Data:** [OurAirports](https://ourairports.com/data/) by David Megginson and contributors, public domain.
- **Libraries and tools:** [pandas](https://pandas.pydata.org/), [SQLAlchemy](https://www.sqlalchemy.org/), [PyMySQL](https://github.com/PyMySQL/PyMySQL), [pytest](https://pytest.org/), [uv](https://docs.astral.sh/uv/), and the official [python](https://hub.docker.com/_/python) and [mariadb](https://hub.docker.com/_/mariadb) Docker images.
- Written for Data Project 1 (Fall 2026), "Build Your Own Containerized ETL Pipeline".

## License

The code is released under the MIT License; see [LICENSE](LICENSE). The OurAirports data is in the public domain.
