"""Extract CBS scores and reproduce the additional sensitivity summaries."""
import csv
import io
import sys
from collections import defaultdict
from itertools import accumulate
from pathlib import Path
from zipfile import ZipFile

def read(path):
    with path.open(encoding="utf-8-sig") as stream:
        return list(csv.DictReader(stream))

def write(path, rows):
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

def prepare_scores(raw, work):
    with ZipFile(raw / "86296NED-202609180000.zip") as archive:
        def table(name):
            return csv.DictReader(io.TextIOWrapper(archive.open(name + ".csv"), encoding="utf-8-sig"), delimiter=";")
        measure = next(r["Identifier"] for r in table("MeasureCodes")
                       if r["MeasureGroupId"] == "missing_37" and r["Title"] == "Gemiddelde score")
        rows = []
        for row in table("Observations"):
            code = row["WijkenEnBuurten"]
            if row["Measure"] != measure or row["Perioden"] != "2024JJ00" or code[2:6] != "0599" or not row["Value"]:
                continue
            level = {"BU": "buurt", "WK": "wijk", "GM": "gemeente"}[code[:2]]
            item = dict(level=level, buurtcode="", wijkcode="", gemeentecode="", ses_woa_mean_score=row["Value"].replace(",", "."))
            item[level + "code"] = code
            rows.append(item)
    assert len(rows) == len({r[r["level"]+"code"] for r in rows}) == 92
    write(work / "CBS_2024_SES_Provisional_Join.csv", rows)
    for filename in ("2026-cbs_vk100_2024_v2.zip", "WijkBuurtkaart_2024_v3.zip",
                     "rivm_nsl_20260401_gm_NO22024.zip",
                     "CLMS_HRLVLCC_TCD_S2024_R10m_E39N32_03035_V01_R00.tif"):
        link = work / filename
        if not link.exists():
            link.symlink_to((raw / filename).resolve())

def summarise(out):
    area = read(out / "Rotterdam_priority_area_results.csv")
    comparison = read(out / "Rotterdam_priority_comparison.csv")
    baseline = {r["area_code"]: r for r in area if r["specification"] == "baseline"}
    totals = defaultdict(lambda: [0, 0.0, 0.0])
    for r in read(out / "Rotterdam_residential_grid.csv"):
        w = int(r["population"])
        v = totals[r["buurt"]]
        v[0] += w
        v[1] += w * float(r["no2_ug_m3"])
        v[2] += w * float(r["canopy_300m"])
    scores = [(c, w, n/w, g/w, float(baseline[c]["ses"])) for c, (w,n,g) in totals.items() if baseline[c]["ses"]]
    eligible = sum(r[1] for r in scores)
    assert eligible == 664995
    def cutoff(index, percent):
        ranked = sorted(scores, key=lambda r: r[index])
        return next(r[index] for r,w in zip(ranked,accumulate(r[1] for r in ranked)) if 100*w>=percent*eligible)
    tail_rows = []
    for tail in range(5,101,5):
        n,g,s = cutoff(2,100-tail),cutoff(3,tail),cutoff(4,tail)
        chosen = sorted(c for c,w,x,y,z in scores if x>=n and y<=g and z<=s)
        pop = sum(totals[c][0] for c in chosen)
        tail_rows.append(dict(tail_pct=tail,no2_min_ug_m3=n,canopy_max_pct=g,ses_woa_max=s,
            selected_neighbourhoods=len(chosen),selected_residents=pop,eligible_residents=eligible,
            selected_pct_of_eligible=round(100*pop/eligible,4),afrikaanderwijk_qualifies="BU05991086" in chosen,
            selected_area_codes=" | ".join(chosen),selected_area_names=" | ".join(baseline[c]["area_name"] for c in chosen)))
    assert tail_rows[3]["selected_residents"] == 8175 and tail_rows[-1]["selected_residents"] == eligible
    write(out / "Rotterdam_Tail_Sensitivity_5_to_100.csv",tail_rows)
    from bisect import bisect_left
    groups=defaultdict(lambda:[0,0.])
    cuts=[cutoff(4,q) for q in (20,40,60,80)]
    for _,w,n,_,s in scores:
        v=groups[bisect_left(cuts,s)]
        v[0]+=w;v[1]+=w*n
    write(out/"Rotterdam_SES_exposure_groups.csv",[dict(group_low_to_high=i+1,residents=w,no2_ug_m3=round(n/w,4)) for i,(w,n) in sorted(groups.items())])
    n,g,s=(float(comparison[0][k]) for k in ("no2_cut","canopy_cut","ses_cut"))
    districts=[]
    for r in area:
        if r["specification"]!="district":
            continue
        checks=(float(r["no2_ug_m3"])>=n,float(r["canopy_pct"])<=g,float(r["ses"])<=s if r["ses"] else "")
        districts.append(dict(r,passes_no2=checks[0],passes_canopy=checks[1],passes_ses=checks[2],qualifies=all(checks) if r["ses"] else ""))
    assert len(districts)==19 and sum(r["qualifies"] is True for r in districts)==0
    write(out/"Rotterdam_fixed_cutoff_district_results.csv",districts)

if __name__=="__main__":
    mode = sys.argv[1]
    raw, work, out = map(Path,sys.argv[2:])
    work.mkdir(parents=True,exist_ok=True)
    prepare_scores(raw,work) if mode == "prepare" else summarise(out)
