# Reproducing the Rotterdam clean-air priority analysis

A Planetary Health Design Lab project developed by Emmanuel Ifechukwude Benyeogor.

## Interactive dashboard

[Open the Rotterdam Clean Air Priority dashboard](https://rotterdam-clean-air-priority.streamlit.app/)

Compare screening scenarios, search neighbourhoods by name or CBS code, and see which areas and how many residents are flagged. The dashboard also shows how the shortlist changes across the 5–100% tail cutoffs, how it changes when historical park proximity replaces tree canopy, and the modelled NO₂, canopy and resident counts around the candidate corridors. You can download filtered area results as a CSV.

The hosted dashboard uses the reference tables in this repository. The hosted residential-grid map uses a reference extract of grid coordinates and area codes. A local run uses the regenerated grid. If Streamlit prompts you to sign in, use an account that has been granted access.

This workflow answers a descriptive question. Which Rotterdam neighbourhoods are jointly flagged by high modelled residential NO₂, low nearby tree canopy and low socioeconomic status, and how does that shortlist change when the inputs or decision rule change? A separate corridor screen examines whether the candidate streets provide contrasting settings for future intervention modelling.

## 1. Install and run

Open this folder in VS Code and use its integrated terminal with Miniforge. Create a fresh environment to preserve any existing installation. The environment recipe specifies dependency versions to the minor release.

```bash
conda env create --name rotterdam-repro --file environment.yml
conda activate rotterdam-repro
python -c "from osgeo import gdal; print(gdal.VersionInfo())"
mkdir -p data/raw
```

Place the five original files listed below in `data/raw/` without extracting the ZIPs. Run the following from this folder. The hash check detects files with the same name but different contents.

```bash
shasum -a 256 -c SHA256SUMS
bash run.sh
python scripts/check_results.py
```

To use a separate data or output directory, pass both paths to `bash run.sh /path/to/raw /path/to/results` and pass the output path to `python scripts/check_results.py /path/to/results`. Use the environment's `python` to access GDAL. The workflow stages temporary files and writes derived tables to the chosen results directory.

## 2. Retrieve the exact source editions

| File | Source and role |
|---|---|
| `rivm_nsl_20260401_gm_NO22024.zip` | RIVM [25 m annual mean NO₂ download](https://data.rivm.nl/data/alo/rivm_nsl_20260401_gm_NO22024.zip). Model year 2024, units µg/m³, Dutch RD New (EPSG:28992). |
| `2026-cbs_vk100_2024_v2.zip` | CBS [2024 100 m statistics grid, corrected v2](https://geodata.cbs.nl/files/Vierkant_statistiek/2024/2026-cbs_vk100_2024_v2.zip). Use total inhabitants and the published grid ID. |
| `WijkBuurtkaart_2024_v3.zip` | CBS [2024 wijk and buurt boundaries v3](https://geodata.cbs.nl/files/Wijkenbuurtkaart/WijkBuurtkaart_2024_v3.zip). Use Rotterdam municipality GM0599 and retain the published buurt and wijk codes and land masks. |
| `86296NED-202609180000.zip` | CBS [SES-WOA StatLine table 86296NED](https://www.cbs.nl/nl-nl/cijfers/detail/86296NED), 18 September 2026 bulk-edition filename. Use provisional 2024 mean scores on the table's 2025 geography. If CBS supplies a newer export, use the hash to distinguish it and document a rerun before substituting it. |
| `CLMS_HRLVLCC_TCD_S2024_R10m_E39N32_03035_V01_R00.tif` | Copernicus [2024 Tree Cover Density COG, tile E39N32](https://browser.stac.dataspace.copernicus.eu/collections/clms_vlcc_tree-cover-density_europe_10m_yearly_v1/items/CLMS_HRLVLCC_TCD_S2024_R10m_E39N32_03035_V01_R00). Download the 10 m density raster asset, EPSG:3035. Values 0–100 are percent crown cover. |

Two source extracts are pinned in the checksum manifest. The road extract is in this repository. Copy the park GeoJSON from the [starter archive](https://chatgpt.com/library?file_id=libfile_9023d79eeaa081919689afa387932537&account_id=personal) into `reference_inputs/` if it is absent from your checkout.

- **Parks**. From the [CBS Bestand Bodemgebruik 2017 WFS](https://service.pdok.nl/cbs/bestand-bodemgebruik-2017/wfs/v1_0), request type `bestandbodemgebruik:BBG2017` within RD bounds `53000,423000,107000,452000`. Page through GetFeature responses with `startIndex`, retain `bg2017=40` park/public garden features, preserve EPSG:28992 and deduplicate by source feature ID. The archived extract contains 793 features. The bounding box extends beyond the municipality to capture nearby parks outside Rotterdam.
- **Road links**. From the [PDOK NWB road API](https://api.pdok.nl/rws/nationaal-wegenbestand-wegen/ogc/v1/collections/wegvakken/items), filter `gme_naam = 'Rotterdam' AND stt_naam IN ('Martinus Steijnstraat','De la Reystraat','Tweebosstraat','Kievitslaan','Westzeedijk')` with `limit=200`, `f=json`. The archived response pins the geometries for NWB links 188269016, 601248282 and 601248283. A current API download can differ from that snapshot.

## 3. Join the layers and audit coverage

1. In the CBS bulk export, identify the SES-WOA mean measure from `MeasureCodes` using group `missing_37` and title `Gemiddelde score`. Select period `2024JJ00` in `Observations`, extract Rotterdam municipality, wijk and buurt rows, and check code uniqueness. Join by published area code. Retain missing SES as missing. District specifications use published wijk scores.
2. Assign positive-population 100 m cells to Rotterdam land buurten by cell-centre containment, and derive wijk codes from the buurt hierarchy. Record the 6,413 included cells representing 665,750 residents. The published municipality total is 670,610. Raster completeness within the retained cells and coverage of the municipality's residents are distinct quantities.
3. Compute the cell's 2024 NO₂ mean from raster pixel overlap areas. For canopy, transform the cell centre into EPSG:3035 and compute the mean of valid pixel-centre values inside 100, 300 and 500 m circular buffers. Retain zero canopy as a valid observation. The workflow checks canopy validity in these buffers.
4. Aggregate both continuous measures by resident count. For an area with cells indexed by i, the mean exposure is sum(population_i × NO₂_i) divided by sum(population_i). The same weighting applies to canopy. For the fractional assignment sensitivity, allocate a cell's population to intersecting buurten in proportion to their eligible land overlap, use fragment-specific NO₂ means, and retain the original cell-centre canopy value. This assumes uniform population within the eligible overlaps.
5. Report eligibility before screening. At buurt level, 76 of 85 areas have scores, covering 664,995 residents. The remaining 755 included residents have missing buurt SES. At wijk level 15 of 19 areas have scores, with 235 residents in areas without a score. The mixed geography editions remain a limitation even when codes match.

## 4. Define the baseline and stress-test it

For each indicator, sort eligible areas by the indicator value and cumulate the resident weights. The weighted quantile is the first area value at which cumulative weight reaches the specified share. Apply the baseline as a joint rule with inclusive cutoffs. Eligible areas must have NO₂ at or above its 80th percentile, 300 m canopy at or below its 20th percentile, and SES-WOA at or below its 20th percentile. This puts indicators with different units onto comparable relative thresholds while keeping each requirement explicit. The 20% choice is an analytical convention, and inclusive ties and whole-area assignments can change the fraction flagged.

- Repeat the joint rule using canopy radii of 100 and 500 m, fractional boundary allocation and wijk aggregation with recalculated wijk thresholds. Also apply the fixed buurt thresholds at wijk level to distinguish a change in scale from recalibration. The fixed-threshold wijk check uses district means at the precision exported in the area table.
- Compare with an NO₂-only rule on the same eligible areas and a rank-based rule that screens roughly 10% of eligible residents. The rank rule orders by worst criterion rank, then sum of ranks, then area code. Add whole buurten until reaching the population target.
- Vary all three tail shares together from 5% through 100%, at five-point increments. At a tail share t, use NO₂ quantile 1 − t and canopy and SES quantile t. Report area counts, named membership, and residents. At 100%, every eligible area qualifies. This is an endpoint check.
- Compare selections on a common population grid. On shared eligibility, weight cell-level minimum membership by the resident count for the overlap numerator and maximum membership for the union denominator. Report both the resulting population-weighted Jaccard overlap and the estimated residents retained, added and removed. Overlap under fractional allocation is approximate.
- Replace canopy with the population-weighted mean straight-line distance from residential cell centres to 2017 park/public garden polygons. Use its upper 20% tail, holding NO₂ and SES thresholds fixed. The workflow tests that each nearest-park distance is less than the distance to the extraction bounds. It compares NO₂ against the baseline threshold using the exported area means rounded to four decimal places. This metric captures historical park proximity. Entrance locations, access rights and walkable routes require separate data.

## 5. Evaluate candidate streets

Use the archived NWB lines for Martinus Steijnstraat (188269016) and the selected Kievitslaan approach (Westzeedijk) segments (601248282, 601248283). Calculate 50, 100 and 300 m buffers. Record the area means of valid 2024 NO₂ and canopy pixels whose centres fall within each buffer, their valid/total pixel counts, and population summed across Rotterdam grid cells whose centres fall inside each buffer. The reference table counts 5 and 1 populated cells at 100 m, respectively. Population totals therefore depend on the buffer and coarse grid alignment. The street values describe the selected road links and buffers. They do not inherit neighbourhood-level priority status.

Record planning relevance with the two municipal decisions, [Rotterdam gmb-2026-400548](https://zoek.officielebekendmakingen.nl/gmb-2026-400548.html) and [Rotterdam gmb-2026-111045](https://zoek.officielebekendmakingen.nl/gmb-2026-111045.html). The 2024 environmental layers and subsequent planning decisions refer to different periods. Confirm segment extents and obtain traffic volumes and fleet composition, street width and building height, and intervention constraints before treating this pair as feasible for modelling.

## 6. Check the result tables

| Check | Pinned result |
|---|---|
| Baseline | Afrikaanderwijk (BU05991086) alone, 8,175 residents. Its mean NO₂ is 21.0549 µg/m³, mean 300 m canopy 0.7991%, SES-WOA −0.582. |
| Tail sweep | No areas at 5%, 10% or 15%. One area at 20% (8,175 residents) and four at 25% and 30% (43,055 residents). All 76 eligible areas at 100% (664,995 residents). |
| Wijk scale | Zero selected with recalibrated or fixed thresholds. |
| Historical park proximity | Zero selected. Afrikaanderwijk's mean distance is about 179.4 m, below the adverse cutoff of about 271.4 m. |
| 100 m corridor screen | Martinus Steijnstraat and selected Kievitslaan approach links respectively had area mean NO₂ of 19.032 and 22.751 µg/m³, canopy of 2.090% and 28.778%, and 485 and 105 residents by the grid-centre rule. |

The priority script writes the grid, area and comparison tables and a priority map. The summary script writes the tail sweep, SES exposure groups and fixed-threshold district table. The park and corridor scripts write their own tables. The checker compares five regenerated CSVs with pinned copies in `expected/` and checks the key population and district counts. The dashboard, first-qualifying-cutoff map, and 2025 boundary edition check are outside this runner.

## 7. Statistical interpretation and references

The unit of screening is the area. Population weighting gives a resident-based summary of modelled residential ambient concentration. It assumes a common concentration for residents within each assigned cell and omits time away from home and indoor exposure. SES-WOA measures area socioeconomic conditions. Individual deprivation and individual health cannot be inferred from an area score. The reported numbers describe the included inputs and decision rules. Sampling p-values are outside this design. The sensitivity analyses quantify dependence on definitions and spatial aggregation. They do not quantify modelling error in the source rasters or uncertainty in the residential allocation. Asthma, life expectancy, causal intervention effects, and the direction of trees' effect on NO₂ require separate designs and data. In particular, local aerodynamics can alter the effect of roadside trees.

- Pereira Barboza et al. (2023), European urban greenspace and socioeconomic inequalities. [Environmental Research](https://doi.org/10.1016/j.envres.2023.116891)
- Labib, Lindley and Huck (2020), spatial approaches for measuring green and blue space exposure. [Environmental Research](https://doi.org/10.1016/j.envres.2019.108869)
- Buzzelli (2020), modifiable areal unit problem and scale sensitivity. [International Encyclopedia of Human Geography](https://pmc.ncbi.nlm.nih.gov/articles/PMC7151983/)
- Konijnendijk (2023), urban canopy and green-space proximity as distinct dimensions. [Journal of Forestry Research](https://doi.org/10.1007/s11676-022-01523-z)
- Fry et al., roadside trees and measured urban air pollution. [Environmental Science: Atmospheres](https://doi.org/10.1039/D4EA00157E)
- California OEHHA (2021), an example of percentile-based cumulative screening. Rotterdam's joint 20% rule is study-defined. [CalEnviroScreen 4.0](https://oehha.ca.gov/sites/default/files/media/downloads/calenviroscreen/report/calenviroscreen40reportf2021.pdf)

## 8. Code and data licences

The Python scripts and `run.sh` are available under the MIT License. See `LICENSE`. The spatial extracts retain the source licences below.

- `reference_inputs/CBS_BBG2017_class40_Rotterdam_region.geojson` uses Statistics Netherlands (CBS), [Bestand Bodemgebruik 2017](https://www.pdok.nl/ogc-webservices/-/article/cbs-bestand-bodemgebruik-2017), under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The source was filtered to class 40 park and public garden features within the Rotterdam study bounds, deduplicated and exported as GeoJSON.
- `reference_inputs/NWB_rotterdam_roads.geojson` uses Rijkswaterstaat (RWS), [Nationaal Wegenbestand – Wegen via PDOK](https://api.pdok.nl/rws/nationaal-wegenbestand-wegen/ogc/v1?f=html), under [CC0 1.0](https://creativecommons.org/publicdomain/zero/1.0/). The archived response is a subset of road features for the selected streets.

## 9. Prepare the public release

Review the staged file list before making the GitHub repository public. Keep raw data, scratch files, private correspondence and agreements, and manuscript working drafts outside the repository. Document code authorship and your chosen code licence. Confirm permission to release any jointly developed materials. The repository includes publisher links and checksums for externally downloaded inputs. In the manuscript, link the release or commit used for the results and carry the data editions, exclusions, sensitivity findings and corridor feasibility limits into Methods and Results.
