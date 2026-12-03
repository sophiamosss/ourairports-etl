"""ETL pipeline that counts open airports by country using OurAirports data.

Stages:
    extract  -> read airports.csv and countries.csv into DataFrames
    transform -> clean, join, and summarize airports by country
    load     -> write the summary to CSV (and optionally to a MySQL database)
"""

import os
import time
from pathlib import Path

import pandas as pd
from sqlalchemy import URL, create_engine

DEFAULT_AIRPORTS_PATH = "data/airports.csv"
DEFAULT_COUNTRIES_PATH = "data/countries.csv"
DEFAULT_OUTPUT_PATH = "output/airport_summary.csv"
DEFAULT_TABLE_NAME = "airport_summary"


def extract(airports_path, countries_path):
    """Read airport and country CSV files into DataFrames.

    keep_default_na=False stops pandas from turning the string "NA"
    (Namibia's country code and North America's continent code) into NaN.
    """
    airports = pd.read_csv(airports_path, keep_default_na=False)
    countries = pd.read_csv(countries_path, keep_default_na=False)

    return airports, countries


def transform(airports, countries):
    """Clean, join, and summarize airport records by country.

    Returns a tuple of (summary DataFrame, number of airport records kept).
    """
    airports = airports.copy()
    countries = countries.copy()

    # Remove duplicate airport records
    airports = airports.drop_duplicates(subset="id")

    # Remove missing or invalid country codes
    airports = airports[
        airports["iso_country"].isin(countries["code"])
    ]

    # Exclude closed airports
    airports = airports[airports["type"] != "closed"]

    # Rename country columns to avoid naming conflicts
    countries = countries.rename(columns={
        "code": "iso_country",
        "name": "country_name"
    })

    # Join airports with country information
    merged = airports.merge(
        countries[["iso_country", "country_name", "continent"]],
        on="iso_country",
        how="inner",
        validate="many_to_one"
    )

    # Count the number of airports retained after cleaning
    accepted_records = len(merged)

    # Count airports by country
    summary = (
        merged.groupby(
            ["iso_country", "country_name", "continent"]
        )
        .size()
        .reset_index(name="airport_count")
    )

    # Sort results by country code
    summary = summary.sort_values("iso_country").reset_index(drop=True)

    return summary, accepted_records


def load(summary, output_path):
    """Save the transformed DataFrame to a CSV file."""
    output_path = Path(output_path)

    # Create the output directory if it does not exist
    output_path.parent.mkdir(parents=True, exist_ok=True)

    # Save the results
    summary.to_csv(output_path, index=False)


def get_database_url(env=None):
    """Build a database URL from environment variables, or return None.

    Database loading is optional. It is enabled when DB_HOST is set; the
    remaining settings are DB_PORT (default 3306), DB_USER, DB_PASSWORD,
    and DB_NAME. Credentials are never hard-coded.
    """
    env = os.environ if env is None else env

    host = env.get("DB_HOST")
    if not host:
        return None

    return URL.create(
        drivername="mysql+pymysql",
        username=env.get("DB_USER"),
        password=env.get("DB_PASSWORD"),
        host=host,
        port=int(env.get("DB_PORT", "3306")),
        database=env.get("DB_NAME"),
    )


def load_to_database(summary, database_url, table_name=DEFAULT_TABLE_NAME):
    """Write the summary to a database table, replacing any previous run.

    Returns the number of rows written.
    """
    engine = create_engine(database_url)
    try:
        with engine.begin() as connection:
            summary.to_sql(
                table_name, connection, if_exists="replace", index=False
            )
    finally:
        engine.dispose()

    return len(summary)


def run_pipeline(
    airports_path=None,
    countries_path=None,
    output_path=None,
    database_url=None,
):
    """Run the complete ETL pipeline, report run metrics, and return the summary.

    Paths default to the AIRPORTS_PATH, COUNTRIES_PATH, and OUTPUT_PATH
    environment variables, then to the sample files in data/.
    """
    airports_path = airports_path or os.environ.get(
        "AIRPORTS_PATH", DEFAULT_AIRPORTS_PATH
    )
    countries_path = countries_path or os.environ.get(
        "COUNTRIES_PATH", DEFAULT_COUNTRIES_PATH
    )
    output_path = output_path or os.environ.get(
        "OUTPUT_PATH", DEFAULT_OUTPUT_PATH
    )
    database_url = database_url or get_database_url()

    start_time = time.perf_counter()

    # Extract
    airports, countries = extract(airports_path, countries_path)
    records_read = len(airports)

    # Transform
    summary, accepted_records = transform(airports, countries)

    # Load
    load(summary, output_path)
    database_rows = None
    if database_url is not None:
        database_rows = load_to_database(summary, database_url)

    # Calculate run metrics
    records_rejected = records_read - accepted_records
    records_written = len(summary)
    elapsed_time = time.perf_counter() - start_time

    # Display results
    print("\nAirport Summary:")
    print(summary.to_string(index=False))

    # Display run metrics
    print("\nETL Run Metrics")
    print("----------------------------")
    print(f"Airport records read: {records_read}")
    print(f"Country records read: {len(countries)}")
    print(f"Airport records rejected: {records_rejected}")
    print(f"Airport records accepted: {accepted_records}")
    print(f"Summary records written: {records_written}")
    print(f"Elapsed time: {elapsed_time:.4f} seconds")
    print(f"Output saved to: {output_path}")
    if database_rows is not None:
        print(
            f"Database rows written: {database_rows} "
            f"(table '{DEFAULT_TABLE_NAME}')"
        )
    else:
        print("Database load: skipped (DB_HOST not set)")

    return summary


def main():
    """Command-line entry point used by ``ourairports-etl`` and the container."""
    run_pipeline()


if __name__ == "__main__":
    main()
