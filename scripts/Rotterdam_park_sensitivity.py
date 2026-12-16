"""Usage: /usr/bin/python3 Rotterdam_park_sensitivity.py parks.geojson analysis_directory
Input parks must be EPSG:28992. Select CBS BBG class 40 before running.
"""
import csv
import sys
from collections import defaultdict
from pathlib import Path
import numpy as np
from osgeo import ogr
ogr.UseExceptions()
path, root=Path(sys.argv[1]),Path(sys.argv[2])
ds=ogr.Open(str(path))
parks=[f.GetGeometryRef().Clone().MakeValid() for f in ds.GetLayer()]
assert parks
with (root/'Rotterdam_residential_grid.csv').open(encoding='utf-8-sig') as f:
    grid=list(csv.DictReader(f))
with (root/'Rotterdam_priority_area_results.csv').open(encoding='utf-8-sig') as f:
    areas={r['area_code']:r for r in csv.DictReader(f) if r['specification']=='baseline'}
def save(name,rows):
    with (root/name).open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
bounds=np.array([p.GetEnvelope() for p in parks])
stats=defaultdict(lambda:np.zeros(3))
for row in grid:
    x,y,p=float(row['x']),float(row['y']),int(row['population'])
    lower=np.hypot(np.maximum(np.maximum(bounds[:,0]-x,x-bounds[:,1]),0),np.maximum(np.maximum(bounds[:,2]-y,y-bounds[:,3]),0))
    pt=ogr.Geometry(ogr.wkbPoint);pt.AddPoint_2D(x,y)
    best=float('inf')
    for i in np.argsort(lower):
        if lower[i]>=best:break
        best=min(best,parks[i].Distance(pt))
    assert best < min(x-53000,107000-x,y-423000,452000-y), 'Search bounds may truncate nearest park'
    row['park_distance_m']=round(best,4)
    stats[row['buurt']]+=np.array([p,p*best,p*(best<=300)])
assert sum(int(r['population']) for r in grid)==665750
eligible=[c for c in stats if areas[c]['ses']]
assert sum(stats[c][0] for c in eligible)==664995
ranked=sorted(eligible,key=lambda c:stats[c][1]/stats[c][0])
cut=next(c for i,c in enumerate(ranked) if sum(stats[j][0] for j in ranked[:i+1])>=.8*664995)
dist_cut=stats[cut][1]/stats[cut][0]
with (root/'Rotterdam_priority_comparison.csv').open(encoding='utf-8-sig') as f:
    baseline=next(csv.DictReader(f))
no_cut, ses_cut=map(float,(baseline['no2_cut'],baseline['ses_cut']))
old={c for c in eligible if areas[c]['status']=='selected'}
new={c for c in eligible if stats[c][1]/stats[c][0]>=dist_cut and float(areas[c]['no2_ug_m3'])>=no_cut and float(areas[c]['ses'])<=ses_cut}
for row in grid:row['selected_park_proximity']=int(row['buurt'] in new)
rows=[]
for c,(p,d,near) in sorted(stats.items()):
    rows.append(dict(buurtcode=c,buurt=areas[c]['area_name'],population=int(p),no2_ug_m3=areas[c]['no2_ug_m3'],ses=areas[c]['ses'],canopy_pct_300m=areas[c]['canopy_pct'],mean_park_distance_m=round(d/p,3),residents_within_300m=int(near),canopy_selected=int(c in old),park_selected=int(c in new),change='missing_SES' if c not in eligible else 'stay' if c in old&new else 'enter' if c in new else 'leave' if c in old else 'neither'))
save('Rotterdam_park_proximity_by_buurt.csv',rows)
save('Rotterdam_park_proximity_grid.csv',grid)
print('Park features',len(parks),'distance cutoff',dist_cut)
for k,codes in [('stay',old&new),('enter',new-old),('leave',old-new)]:
    print(k, sum(stats[c][0] for c in codes),[r for r in rows if r['change']==k])
print('Afrikaanderwijk',next(r for r in rows if r['buurtcode']=='BU05991086'))
