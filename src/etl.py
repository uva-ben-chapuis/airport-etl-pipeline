"""Airport ETL: count airports per country using the OurAirports data.

Reads airports.csv and countries.csv, cleans them up, adds the country
names, and writes a summary table to the output folder.

Run with:  python -m src.etl
"""

import json
import logging
import os
import sys
import time
from pathlib import Path

import pandas as pd

log = logging.getLogger("airport_etl")

# columns we need from each file (the rest are ignored)
AIRPORT_COLUMNS = ["id", "ident", "type", "name", "iso_country"]
COUNTRY_COLUMNS = ["code", "name"]

# airport types we keep, and which summary column each one is counted in
TYPE_TO_COLUMN = {
    "large_airport": "large_airports",
    "medium_airport": "medium_airports",
    "small_airport": "small_airports",
}
SUMMARY_COLUMNS = [
    "country_code",
    "country_name",
    "large_airports",
    "medium_airports",
    "small_airports",
    "total_airports",
]

# defaults point at the sample data, override with environment variables
DEFAULT_AIRPORTS_CSV = "data/airports_sample.csv"
DEFAULT_COUNTRIES_CSV = "data/countries_sample.csv"
DEFAULT_OUTPUT_DIR = "output"


def read_csv_as_text(path, required_columns):
    """Read a CSV with every value as text and check the columns we need.

    Everything is read as text on purpose. Namibia's country code is "NA",
    and pandas would turn that into a missing value if we let it guess.
    """
    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f"Input file not found: {path}")

    table = pd.read_csv(path, dtype=str, keep_default_na=False)

    missing = [col for col in required_columns if col not in table.columns]
    if missing:
        raise ValueError(f"{path} is missing column(s): {', '.join(missing)}")
    return table


def extract(airports_path, countries_path):
    """Read the airports and countries files."""
    airports = read_csv_as_text(airports_path, AIRPORT_COLUMNS)
    countries = read_csv_as_text(countries_path, COUNTRY_COLUMNS)
    log.info("Read %d airports and %d countries", len(airports), len(countries))
    return airports, countries


def standardize(airports, countries):
    """Strip spaces from the key columns and upper-case the country codes."""
    airports = airports.copy()
    countries = countries.copy()

    for col in ["id", "type", "iso_country"]:
        airports[col] = airports[col].str.strip()
    countries["code"] = countries["code"].str.strip()

    airports["iso_country"] = airports["iso_country"].str.upper()
    countries["code"] = countries["code"].str.upper()
    return airports, countries


def split_invalid(airports, countries):
    """Split airports into valid rows and rejected rows.

    A row is rejected if it has no id, no country code, or a country code
    that isn't in the countries file. Rejected rows get a reject_reason.
    """
    reason = pd.Series("", index=airports.index)
    # later lines win, so a missing id is reported first
    reason[~airports["iso_country"].isin(set(countries["code"]))] = "unknown country code"
    reason[airports["iso_country"] == ""] = "missing country code"
    reason[airports["id"] == ""] = "missing id"

    bad = reason != ""
    rejected = airports[bad].copy()
    rejected["reject_reason"] = reason[bad]
    valid = airports[~bad]
    return valid.reset_index(drop=True), rejected.reset_index(drop=True)


def remove_duplicates(airports):
    """Keep only the first row for each airport id."""
    return airports.drop_duplicates(subset="id", keep="first").reset_index(drop=True)


def filter_types(airports):
    """Keep large, medium and small airports. Drops closed ones, heliports, etc."""
    keep = airports["type"].isin(TYPE_TO_COLUMN)
    return airports[keep].reset_index(drop=True)


def join_countries(airports, countries):
    """Add a country_name column by matching the country code."""
    names = countries[["code", "name"]].drop_duplicates(subset="code")
    names = names.rename(columns={"code": "iso_country", "name": "country_name"})
    return airports.merge(names, on="iso_country", how="inner")


def summarize(airports):
    """Count airports per country and type, biggest countries first."""
    counts = airports.groupby(["iso_country", "country_name", "type"]).size()
    counts = counts.unstack("type", fill_value=0)
    counts = counts.reindex(columns=list(TYPE_TO_COLUMN), fill_value=0)
    counts = counts.rename(columns=TYPE_TO_COLUMN).reset_index()
    counts.columns.name = None
    counts = counts.rename(columns={"iso_country": "country_code"})

    counts["total_airports"] = counts[list(TYPE_TO_COLUMN.values())].sum(axis=1)
    counts = counts.sort_values(
        ["total_airports", "country_code"], ascending=[False, True]
    )
    return counts[SUMMARY_COLUMNS].reset_index(drop=True)


def transform(airports, countries):
    """Run all the cleaning steps.

    Returns the summary table, the rejected rows, and a dict of row counts.
    """
    records_read = len(airports)

    airports, countries = standardize(airports, countries)
    valid, rejected = split_invalid(airports, countries)
    deduped = remove_duplicates(valid)
    kept = filter_types(deduped)
    joined = join_countries(kept, countries)
    summary = summarize(joined)

    metrics = {
        "records_read": records_read,
        "records_rejected": len(rejected),
        "duplicates_removed": len(valid) - len(deduped),
        "filtered_out_by_type": len(deduped) - len(kept),
        "airports_counted": len(joined),
        "records_written": len(summary),
    }
    return summary, rejected, metrics


def load(summary, rejected, output_dir):
    """Save the summary and the rejected rows as CSV files.

    In Docker, output_dir is a folder mounted from the host, so the files
    are still there after the container stops.
    """
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    paths = {
        "summary": output_dir / "airports_by_country.csv",
        "rejected": output_dir / "rejected_airports.csv",
    }
    summary.to_csv(paths["summary"], index=False)
    rejected.to_csv(paths["rejected"], index=False)
    log.info("Wrote %d rows to %s", len(summary), paths["summary"])
    return paths


def write_metrics(metrics, output_dir):
    """Save the run numbers as run_metrics.json."""
    path = Path(output_dir) / "run_metrics.json"
    path.write_text(json.dumps(metrics, indent=2) + "\n", encoding="utf-8")
    return path


def run_pipeline(airports_path, countries_path, output_dir):
    """Run extract, transform and load. Returns the run metrics."""
    start = time.perf_counter()

    airports, countries = extract(airports_path, countries_path)
    summary, rejected, metrics = transform(airports, countries)
    load(summary, rejected, output_dir)

    metrics["elapsed_seconds"] = round(time.perf_counter() - start, 3)
    write_metrics(metrics, output_dir)
    return metrics


def main():
    """Run the pipeline using the paths from the environment. Returns an exit code."""
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        stream=sys.stdout,
    )
    airports_path = os.environ.get("AIRPORTS_CSV", DEFAULT_AIRPORTS_CSV)
    countries_path = os.environ.get("COUNTRIES_CSV", DEFAULT_COUNTRIES_CSV)
    output_dir = os.environ.get("OUTPUT_DIR", DEFAULT_OUTPUT_DIR)

    try:
        metrics = run_pipeline(airports_path, countries_path, output_dir)
    except (FileNotFoundError, ValueError) as error:
        log.error("Pipeline failed: %s", error)
        return 1

    log.info("Run metrics: %s", json.dumps(metrics))
    return 0


if __name__ == "__main__":
    sys.exit(main())
