"""Tests for the airport ETL pipeline. Each test uses a tiny fixed input."""

import json
from pathlib import Path

import pandas as pd
import pytest

from src import etl

ROOT = Path(__file__).resolve().parent.parent


def make_airports(rows):
    """Build an airports table from (id, type, country) tuples."""
    return pd.DataFrame(
        [
            {
                "id": id_,
                "ident": "X" + id_,
                "type": type_,
                "name": "Airport " + id_,
                "iso_country": country,
            }
            for id_, type_, country in rows
        ]
    )


def make_countries(rows):
    """Build a countries table from (code, name) tuples."""
    return pd.DataFrame([{"code": code, "name": name} for code, name in rows])


def write_file(path, text):
    path.write_text(text, encoding="utf-8")
    return path


def read_text_csv(path):
    return pd.read_csv(path, dtype=str, keep_default_na=False)


# ---- extract ----

def test_extract_reads_expected_rows_and_fields(tmp_path):
    airports_csv = write_file(
        tmp_path / "airports.csv",
        "id,ident,type,name,iso_country\n"
        "1,AAA,large_airport,First Airport,US\n"
        "2,BBB,small_airport,Second Airport,CA\n",
    )
    countries_csv = write_file(
        tmp_path / "countries.csv", "code,name\nUS,United States\nCA,Canada\n"
    )

    airports, countries = etl.extract(airports_csv, countries_csv)

    assert list(airports.columns) == ["id", "ident", "type", "name", "iso_country"]
    assert airports["id"].tolist() == ["1", "2"]
    assert airports["name"].tolist() == ["First Airport", "Second Airport"]
    assert countries["code"].tolist() == ["US", "CA"]
    assert countries["name"].tolist() == ["United States", "Canada"]


def test_extract_keeps_namibia_code_NA_as_text(tmp_path):
    airports_csv = write_file(
        tmp_path / "airports.csv",
        "id,ident,type,name,iso_country\n1,AAA,large_airport,Walvis Bay,NA\n",
    )
    countries_csv = write_file(tmp_path / "countries.csv", "code,name\nNA,Namibia\n")

    airports, countries = etl.extract(airports_csv, countries_csv)

    assert airports["iso_country"].tolist() == ["NA"]
    assert countries["code"].tolist() == ["NA"]


# ---- invalid or missing data ----

def test_extract_missing_column_gives_clear_error(tmp_path):
    airports_csv = write_file(
        tmp_path / "airports.csv",
        "id,ident,type,name\n1,AAA,large_airport,First Airport\n",
    )
    countries_csv = write_file(tmp_path / "countries.csv", "code,name\nUS,United States\n")

    with pytest.raises(ValueError, match="iso_country"):
        etl.extract(airports_csv, countries_csv)


def test_extract_missing_file_gives_clear_error(tmp_path):
    countries_csv = write_file(tmp_path / "countries.csv", "code,name\nUS,United States\n")

    with pytest.raises(FileNotFoundError, match="nope.csv"):
        etl.extract(tmp_path / "nope.csv", countries_csv)


def test_split_invalid_rejects_blank_id_blank_country_and_unknown_country():
    airports = make_airports(
        [
            ("1", "large_airport", "US"),  # fine
            ("2", "small_airport", ""),  # no country
            ("3", "small_airport", "ZZ"),  # country not in the countries file
            ("", "small_airport", "US"),  # no id
        ]
    )
    countries = make_countries([("US", "United States")])

    valid, rejected = etl.split_invalid(airports, countries)

    assert valid["id"].tolist() == ["1"]
    reasons = dict(zip(rejected["id"], rejected["reject_reason"]))
    assert reasons == {
        "2": "missing country code",
        "3": "unknown country code",
        "": "missing id",
    }


def test_main_returns_1_when_input_file_is_missing(monkeypatch, tmp_path):
    monkeypatch.setenv("AIRPORTS_CSV", str(tmp_path / "missing.csv"))
    monkeypatch.setenv("COUNTRIES_CSV", str(ROOT / "data" / "countries_sample.csv"))
    monkeypatch.setenv("OUTPUT_DIR", str(tmp_path / "out"))

    assert etl.main() == 1


# ---- transform ----

def test_remove_duplicates_keeps_first_row_per_id():
    airports = make_airports(
        [
            ("1", "large_airport", "US"),
            ("1", "small_airport", "US"),  # same id again
            ("2", "small_airport", "CA"),
        ]
    )

    result = etl.remove_duplicates(airports)

    assert result["id"].tolist() == ["1", "2"]
    assert result["type"].tolist() == ["large_airport", "small_airport"]


def test_filter_types_keeps_only_large_medium_small():
    airports = make_airports(
        [
            ("1", "large_airport", "US"),
            ("2", "medium_airport", "US"),
            ("3", "small_airport", "US"),
            ("4", "closed", "US"),
            ("5", "heliport", "US"),
            ("6", "", "US"),
        ]
    )

    result = etl.filter_types(airports)

    assert result["id"].tolist() == ["1", "2", "3"]


def test_join_and_summarize_give_exact_counts():
    airports = make_airports(
        [
            ("1", "large_airport", "US"),
            ("2", "small_airport", "US"),
            ("3", "medium_airport", "NA"),
            ("4", "large_airport", "NA"),
            ("5", "large_airport", "US"),
        ]
    )
    countries = make_countries([("US", "United States"), ("NA", "Namibia")])

    summary = etl.summarize(etl.join_countries(airports, countries))

    assert list(summary.columns) == etl.SUMMARY_COLUMNS
    assert summary.to_dict("records") == [
        {
            "country_code": "US",
            "country_name": "United States",
            "large_airports": 2,
            "medium_airports": 0,
            "small_airports": 1,
            "total_airports": 3,
        },
        {
            "country_code": "NA",
            "country_name": "Namibia",
            "large_airports": 1,
            "medium_airports": 1,
            "small_airports": 0,
            "total_airports": 2,
        },
    ]


def test_transform_metrics_add_up():
    airports = make_airports(
        [
            ("1", "large_airport", "US"),
            ("1", "large_airport", "US"),  # duplicate
            ("2", "heliport", "US"),  # dropped by type
            ("3", "small_airport", "ZZ"),  # rejected, unknown country
            ("4", "small_airport", ""),  # rejected, no country
            ("5", "closed", "NA"),  # dropped by type
        ]
    )
    countries = make_countries([("US", "United States"), ("NA", "Namibia")])

    summary, rejected, metrics = etl.transform(airports, countries)

    assert metrics == {
        "records_read": 6,
        "records_rejected": 2,
        "duplicates_removed": 1,
        "filtered_out_by_type": 2,
        "airports_counted": 1,
        "records_written": 1,
    }
    assert len(rejected) == 2
    assert summary["country_code"].tolist() == ["US"]


# ---- load ----

def test_load_writes_files_with_expected_columns_and_values(tmp_path):
    summary = pd.DataFrame(
        [["US", "United States", 2, 1, 0, 3]], columns=etl.SUMMARY_COLUMNS
    )
    rejected = make_airports([("9", "small_airport", "ZZ")])
    rejected["reject_reason"] = "unknown country code"

    paths = etl.load(summary, rejected, tmp_path / "new_folder" / "output")

    saved_summary = read_text_csv(paths["summary"])
    assert list(saved_summary.columns) == etl.SUMMARY_COLUMNS
    assert saved_summary.iloc[0].tolist() == ["US", "United States", "2", "1", "0", "3"]

    saved_rejected = read_text_csv(paths["rejected"])
    assert saved_rejected["id"].tolist() == ["9"]
    assert saved_rejected["reject_reason"].tolist() == ["unknown country code"]


def test_write_metrics_saves_json(tmp_path):
    path = etl.write_metrics({"records_read": 3, "elapsed_seconds": 0.5}, tmp_path)

    assert path.name == "run_metrics.json"
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved == {"records_read": 3, "elapsed_seconds": 0.5}


# ---- whole pipeline ----

def test_full_pipeline_on_sample_data_matches_expected_file(tmp_path):
    metrics = etl.run_pipeline(
        ROOT / "data" / "airports_sample.csv",
        ROOT / "data" / "countries_sample.csv",
        tmp_path,
    )

    actual = read_text_csv(tmp_path / "airports_by_country.csv")
    expected = read_text_csv(ROOT / "expected" / "airports_by_country.csv")
    pd.testing.assert_frame_equal(actual, expected)

    rejected = read_text_csv(tmp_path / "rejected_airports.csv")
    assert sorted(rejected["reject_reason"]) == [
        "missing country code",
        "unknown country code",
    ]

    metrics.pop("elapsed_seconds")
    assert metrics == {
        "records_read": 18,
        "records_rejected": 2,
        "duplicates_removed": 1,
        "filtered_out_by_type": 3,
        "airports_counted": 12,
        "records_written": 6,
    }
    assert (tmp_path / "run_metrics.json").is_file()
