#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
raw="$(python -c 'from pathlib import Path; import sys; print(Path(sys.argv[1]).resolve())' "${1:-data/raw}")"
out="$(python -c 'from pathlib import Path; import sys; print(Path(sys.argv[1]).resolve())' "${2:-results}")"
mkdir -p "$out"
work="$(mktemp -d)"
trap 'rm -rf "$work"' EXIT
python scripts/summarise.py prepare "$raw" "$work" "$out"
python scripts/Rotterdam_priority_analysis.py "$work" "$out"
python scripts/summarise.py results "$raw" "$work" "$out"
python scripts/Rotterdam_park_sensitivity.py reference_inputs/CBS_BBG2017_class40_Rotterdam_region.geojson "$out"
python scripts/Rotterdam_corridor_check.py "$raw/rivm_nsl_20260401_gm_NO22024.zip" "$raw/CLMS_HRLVLCC_TCD_S2024_R10m_E39N32_03035_V01_R00.tif" "$out/Rotterdam_residential_grid.csv" --output "$out/Rotterdam_Corridor_Empirical_Check.csv"
