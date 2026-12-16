"""Verify regenerated CSVs against the pinned Rotterdam reference run."""
import csv
import math
import sys
from pathlib import Path

root = Path(__file__).resolve().parent.parent
output = Path(sys.argv[1]) if len(sys.argv) > 1 else root / "results"


def read_table(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        return reader.fieldnames, list(reader)


def values_match(expected, actual):
    if expected == actual:
        return True
    try:
        return math.isclose(float(expected), float(actual), rel_tol=1e-10, abs_tol=1e-10)
    except (TypeError, ValueError):
        return False


for reference in sorted((root / "expected").glob("*.csv")):
    columns, expected_rows = read_table(reference)
    actual_columns, actual_rows = read_table(output / reference.name)
    if columns != actual_columns or len(expected_rows) != len(actual_rows):
        sys.exit(f"{reference.name}: different headers or row count")
    for line, (expected, actual) in enumerate(zip(expected_rows, actual_rows), start=2):
        for column in columns:
            if not values_match(expected[column], actual[column]):
                sys.exit(f"{reference.name}:{line} {column}: {actual[column]!r} != {expected[column]!r}")
    print(f"PASS {reference.name} ({len(actual_rows)} rows)")

_, grid = read_table(output / "Rotterdam_residential_grid.csv")
if len(grid) != 6413 or sum(int(row["population"]) for row in grid) != 665750:
    sys.exit("Unexpected grid count or represented population")

_, districts = read_table(output / "Rotterdam_fixed_cutoff_district_results.csv")
district_status = [row["qualifies"] for row in districts]
if len(district_status) != 19 or district_status.count("False") != 15 or district_status.count("") != 4:
    sys.exit("Unexpected eligibility or selection at fixed district cutoffs")

print("PASS residential grid coverage and fixed-cutoff district eligibility")
