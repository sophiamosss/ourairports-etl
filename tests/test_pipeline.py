"""Automated tests for the OurAirports ETL pipeline.

Each test uses a small, fixed input and compares the pipeline's actual
result with a known expected result.
"""

from pathlib import Path

import pandas as pd
import pytest
from sqlalchemy import create_engine

from ourairports_etl.pipeline import (
    extract,
    get_database_url,
    load,
    load_to_database,
    run_pipeline,
    transform,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
SAMPLE_AIRPORTS = PROJECT_ROOT / "data" / "airports.csv"
SAMPLE_COUNTRIES = PROJECT_ROOT / "data" / "countries.csv"
EXPECTED_SUMMARY = PROJECT_ROOT / "expected" / "airport_summary.csv"

SUMMARY_COLUMNS = ["iso_country", "country_name", "continent", "airport_count"]


@pytest.fixture
def countries():
    """Three countries; CA and US share the continent code "NA"."""
    return pd.DataFrame({
        "code": ["CA", "GB", "US"],
        "name": ["Canada", "United Kingdom", "United States"],
        "continent": ["NA", "EU", "NA"],
    })


def test_extract_reads_expected_records_and_fields():
    """Extraction: the sample files give 20 airports and 3 countries with
    the expected columns, and "NA" stays a string (not a missing value)."""
    airports, countries = extract(SAMPLE_AIRPORTS, SAMPLE_COUNTRIES)

    assert len(airports) == 20
    assert list(airports.columns) == ["id", "ident", "name", "type", "iso_country"]
    assert len(countries) == 3
    assert list(countries.columns) == ["code", "name", "continent"]
    assert countries.loc[countries["code"] == "US", "continent"].item() == "NA"
    assert airports.iloc[0].to_dict() == {
        "id": 6523,
        "ident": "00A",
        "name": "Total RF Heliport",
        "type": "heliport",
        "iso_country": "US",
    }


def test_transform_dedupes_filters_closed_and_counts(countries):
    """Transformation: a duplicate id is counted once, closed airports are
    dropped, and the join adds the country name and continent."""
    airports = pd.DataFrame({
        "id": [1, 1, 2, 3, 4],
        "ident": ["A", "A", "B", "C", "D"],
        "name": ["Alpha", "Alpha", "Bravo", "Charlie", "Delta"],
        "type": ["small_airport", "small_airport", "heliport", "closed", "large_airport"],
        "iso_country": ["US", "US", "US", "US", "GB"],
    })

    summary, accepted = transform(airports, countries)

    assert accepted == 3  # ids 1, 2 (US) and 4 (GB)
    assert summary.to_dict("records") == [
        {"iso_country": "GB", "country_name": "United Kingdom",
         "continent": "EU", "airport_count": 1},
        {"iso_country": "US", "country_name": "United States",
         "continent": "NA", "airport_count": 2},
    ]


def test_transform_rejects_missing_or_unknown_country_code(countries):
    """Invalid or missing data: an airport with a blank country code or a
    code not in countries.csv is rejected rather than counted."""
    airports = pd.DataFrame({
        "id": [10, 11, 12],
        "ident": ["X", "Y", "Z"],
        "name": ["Blank Code", "Unknown Code", "Valid"],
        "type": ["small_airport", "small_airport", "small_airport"],
        "iso_country": ["", "ZZ", "CA"],
    })

    summary, accepted = transform(airports, countries)

    assert accepted == 1
    assert summary["iso_country"].tolist() == ["CA"]
    assert summary["airport_count"].tolist() == [1]


def test_load_writes_csv_with_expected_fields_and_values(tmp_path):
    """Loading: the CSV is created (including missing parent folders) and
    contains the same columns and values that were passed in."""
    summary = pd.DataFrame({
        "iso_country": ["CA"],
        "country_name": ["Canada"],
        "continent": ["NA"],
        "airport_count": [5],
    })
    output_path = tmp_path / "nested" / "airport_summary.csv"

    load(summary, output_path)

    saved = pd.read_csv(output_path, keep_default_na=False)
    assert list(saved.columns) == SUMMARY_COLUMNS
    assert saved.to_dict("records") == summary.to_dict("records")


def test_complete_pipeline_matches_expected_output(tmp_path):
    """Complete pipeline: running extract -> transform -> load on the
    sample data produces exactly expected/airport_summary.csv."""
    output_path = tmp_path / "airport_summary.csv"

    run_pipeline(
        airports_path=SAMPLE_AIRPORTS,
        countries_path=SAMPLE_COUNTRIES,
        output_path=output_path,
    )

    assert output_path.read_text() == EXPECTED_SUMMARY.read_text()


def test_load_to_database_writes_expected_rows(tmp_path):
    """Database load (extra credit): rows written to the database table
    match the summary. SQLite stands in for MySQL so no server is needed."""
    summary = pd.DataFrame({
        "iso_country": ["GB", "US"],
        "country_name": ["United Kingdom", "United States"],
        "continent": ["EU", "NA"],
        "airport_count": [5, 5],
    })
    database_url = f"sqlite:///{tmp_path / 'test.db'}"

    rows = load_to_database(summary, database_url)

    assert rows == 2
    engine = create_engine(database_url)
    saved = pd.read_sql("SELECT * FROM airport_summary", engine)
    engine.dispose()
    assert saved.to_dict("records") == summary.to_dict("records")


def test_get_database_url_reads_credentials_from_environment():
    """Database config: credentials come from environment variables, and
    database loading is skipped when DB_HOST is not set."""
    assert get_database_url({}) is None

    url = get_database_url({
        "DB_HOST": "mysql",
        "DB_PORT": "3307",
        "DB_USER": "etl",
        "DB_PASSWORD": "secret",
        "DB_NAME": "airports",
    })
    assert url.drivername == "mysql+pymysql"
    assert (url.host, url.port, url.username, url.password, url.database) == (
        "mysql", 3307, "etl", "secret", "airports"
    )
