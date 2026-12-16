"""Run with Python GDAL bindings, NumPy and Matplotlib.
Usage: python Rotterdam_priority_analysis.py upload output
"""
import csv
import math
import sys
import tempfile
import zipfile
from collections import defaultdict
from pathlib import Path

import numpy as np
from osgeo import gdal, ogr, osr

def save(path, rows):
    with path.open('w', newline='', encoding='utf-8-sig') as stream:
        writer=csv.DictWriter(stream, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)

def rectangle(x,y,side=100):
    return ogr.CreateGeometryFromWkt(f'POLYGON (({x} {y},{x+side} {y},{x+side} {y+side},{x} {y+side},{x} {y}))')

def run(inputs, outputs, scratch):
    outputs.mkdir(exist_ok=True, parents=True)
    for pattern in ('*vk100*.zip','WijkBuurtkaart_2024*.zip','rivm*NO22024.zip'):
        with zipfile.ZipFile(next(inputs.glob(pattern))) as archive:
            for item in archive.namelist():
                if item.endswith(('.gpkg','.tif')):
                    target=scratch/Path(item).name
                    with archive.open(item) as source,target.open('wb') as dest:
                        import shutil
                        shutil.copyfileobj(source,dest)
    boundary=ogr.Open(str(next(scratch.glob('wijkenbuurten*.gpkg'))))
    grid=ogr.Open(str(next(scratch.glob('cbs*.gpkg'))))
    with next(inputs.glob('*SES_Provisional_Join.csv')).open(encoding='utf-8-sig') as stream:
        ses={row[row['level']+'code']:float(row['ses_woa_mean_score']) for row in csv.DictReader(stream) if row['ses_woa_mean_score']}
    levels={}
    for layer,code in [('buurten','buurtcode'),('wijken','wijkcode')]:
        l=boundary.GetLayerByName(layer)
        l.SetAttributeFilter("gemeentecode='GM0599' AND water='NEE'")
        levels[layer]={f[code]:(f[code[:-4]+'naam'],f.GetGeometryRef().Clone().MakeValid(),f['wijkcode']) for f in l}
    mu=boundary.GetLayerByName('gemeenten')
    mu.SetAttributeFilter("gemeentecode='GM0599' AND water='NEE'")
    feature=mu.GetNextFeature()
    xmin,xmax,ymin,ymax=feature.GetGeometryRef().GetEnvelope()
    no=gdal.Open(str(next(scratch.glob('*.tif'))))
    rx,_,_,ry,_,_=no.GetGeoTransform()
    c0=math.floor((xmin-100-rx)/25); r0=math.floor((ry-ymax-100)/25)
    pollution=no.ReadAsArray(c0,r0,math.ceil((xmax+100-rx)/25)-c0,math.ceil((ry-ymin+100)/25)-r0)
    canopy=gdal.Open(str(next(inputs.glob('*E39N32*.tif'))))
    green=canopy.ReadAsArray()
    crs=no.GetSpatialRef(); cs=canopy.GetSpatialRef()
    for s in (crs,cs): s.SetAxisMappingStrategy(osr.OAMS_TRADITIONAL_GIS_ORDER)
    transform=osr.CoordinateTransformation(crs,cs)
    q=grid.GetLayer()
    q.SetSpatialFilterRect(xmin,ymin,xmax,ymax)
    q.SetAttributeFilter('aantal_inwoners>0')
    zones=boundary.GetLayerByName('buurten')
    zones.SetAttributeFilter("gemeentecode='GM0599' AND water='NEE'")
    cells=[]
    for f in q:
        geom=f.GetGeometryRef()
        x,xx,y,yy=geom.GetEnvelope()
        pt=geom.Centroid()
        zones.SetSpatialFilter(geom)
        center=None; pieces={}
        for z in zones:
            code=z['buurtcode']
            zg=levels['buurten'][code][1]
            if zg.Intersects(pt): center=code if center is None else min(center,code)
            if zg.Intersects(geom):
                area=zg.Intersection(geom).GetArea()
                if area>0.0001: pieces[code]=area/10000
        if not center: continue
        def no_mean(g=None):
            li,ri=math.floor((x-rx)/25),math.ceil((xx-rx)/25)
            ti,bi=math.floor((ry-yy)/25),math.ceil((ry-y)/25)
            v=pollution[ti-r0:bi-r0,li-c0:ri-c0]
            xs=rx+25*np.arange(li,ri)
            ys=ry-25*np.arange(ti,bi)
            w=(np.minimum(ys,yy)-np.maximum(ys-25,y))[:,None]*(np.minimum(xs+25,xx)-np.maximum(xs,x))[None,:]
            if g is not None:
                w=np.array([[g.Intersection(rectangle(float(i),float(j)-25,25)).GetArea() if w[a,b]>0 else 0 for b,i in enumerate(xs)] for a,j in enumerate(ys)])
            ok=np.isfinite(v)&(v>=0)&(v<1e10)&(w>0)
            return float(np.average(v[ok],weights=w[ok])) if ok.any() else np.nan
        n=no_mean()
        pg={}
        for code,share in pieces.items():
            pg[code]=n if share>=0.999999 else no_mean(levels['buurten'][code][1].Intersection(geom))
        X,Y,_=transform.TransformPoint(x+50,y+50)
        i=int((3300000-Y)//10);j=int((X-3900000)//10)
        cover={}
        for radius in (100,300,500):
            h=radius//10+1; yy2=np.arange(i-h,i+h+1); xx2=np.arange(j-h,j+h+1)
            mask=(3900005+10*xx2[None,:]-X)**2+(3299995-10*yy2[:,None]-Y)**2<=radius**2
            vals=green[i-h:i+h+1,j-h:j+h+1][mask]
            ok=vals<=100
            assert ok.all()
            cover[radius]=float(vals.mean())
        cells.append((f['crs28992res100m'],x+50,y+50,f['aantal_inwoners'],center,pieces,n,cover,pg))
    assert len(cells)==6413 and sum(c[3] for c in cells)==665750
    specs=[('baseline','buurten',300,False,'joint'),('canopy_100m','buurten',100,False,'joint'),('canopy_500m','buurten',500,False,'joint'),('district','wijken',300,False,'joint'),('area_split','buurten',300,True,'joint'),('exposure_only','buurten',300,False,'no2'),('fixed_budget','buurten',300,False,'budget')]
    result={}; thresholds={}; area_rows=[]
    for name,level,radius,split,rule in specs:
        totals=defaultdict(lambda:np.zeros(3)); allocations=[]
        for _,_,_,pop,center,pieces,n,cover,pg in cells:
            shares={center:1}
            if split:
                sz=sum(pieces.values())
                shares={k:v/sz for k,v in pieces.items()} if sz else shares
            allocation=[]
            for k,share in shares.items():
                code=levels['buurten'][k][2] if level=='wijken' else k
                v=pg.get(k,n) if split else n
                assert np.isfinite(v)
                totals[code]+=pop*share*np.array([1,v,cover[radius]])
                allocation.append((code,share))
            allocations.append(allocation)
        assert abs(sum(v[0] for v in totals.values())-665750)<1e-5
        eligible=set(totals)&set(ses)
        def score(code,idx):
            a=totals[code]
            return a[idx]/a[0] if idx else ses[code]
        def weighted_quantile(idx,q):
            ranked=sorted(eligible,key=lambda c:score(c,idx))
            weights=np.array([totals[c][0] for c in ranked])
            return score(ranked[min(np.searchsorted(weights.cumsum(),q*weights.sum()),len(ranked)-1)],idx)
        no_cut=weighted_quantile(1,.8); green_cut=weighted_quantile(2,.2); ses_cut=weighted_quantile(0,.2)
        thresholds[name]=(no_cut,green_cut,ses_cut)
        selected={c for c in eligible if score(c,1)>=no_cut and (rule=='no2' or (score(c,2)<=green_cut and score(c,0)<=ses_cut))}
        if rule=='budget':
            def rank(idx,reverse):
                ordered=sorted(eligible,key=lambda c:(-score(c,idx) if reverse else score(c,idx),c))
                return {c:i for i,c in enumerate(ordered)}
            ranks=[rank(1,True),rank(2,False),rank(0,False)]
            ordered=sorted(eligible,key=lambda c:(max(r[c] for r in ranks),sum(r[c] for r in ranks),c))
            selected=set(); accumulated=0
            budget=sum(totals[c][0] for c in eligible)*.1
            for c in ordered:
                selected.add(c);accumulated+=totals[c][0]
                if accumulated>=budget:break
        membership=np.array([sum(share for c,share in a if c in selected) for a in allocations])
        valid=np.array([sum(share for c,share in a if c in eligible) for a in allocations])
        result[name]=(membership,valid,len(selected))
        for c,(pop,n,g) in sorted(totals.items()):
            area_rows.append(dict(specification=name,level=level,area_code=c,area_name=levels[level][c][0],population=round(pop,3),no2_ug_m3=round(n/pop,4),canopy_pct=round(g/pop,4),ses=ses.get(c,''),status='selected' if c in selected else 'eligible' if c in eligible else 'missing_SES'))
    w=np.array([c[3] for c in cells])
    base,bvalid,_=result['baseline']
    summary=[]
    for name,(m,valid,n) in result.items():
        # Compare membership over shared eligibility. Fractional allocation
        # uses min overlap per common cell under a uniform population assumption.
        both=np.minimum(bvalid,valid)
        a=np.minimum(base,both); b=np.minimum(m,both)
        stay=np.minimum(a,b)
        summary.append(dict(specification=name,selected_areas=n,residents_selected=round(w@m,2),residents_without_SES=round(w@(1-valid),2),shared_eligible_residents=round(w@both,2),stay_selected=round(w@stay,2),enter=round(w@(b-stay),2),leave=round(w@(a-stay),2),overlap=round((w@stay)/(w@np.maximum(a,b)),4) if w@np.maximum(a,b)>0 else '',no2_cut=thresholds[name][0],canopy_cut=thresholds[name][1],ses_cut=thresholds[name][2]))
    save(outputs/'Rotterdam_priority_comparison.csv',summary)
    save(outputs/'Rotterdam_priority_area_results.csv',area_rows)
    save(outputs/'Rotterdam_residential_grid.csv',[dict(grid_id=c[0],x=c[1],y=c[2],population=c[3],buurt=c[4],wijk=levels['buurten'][c[4]][2],no2_ug_m3=c[6],canopy_100m=c[7][100],canopy_300m=c[7][300],canopy_500m=c[7][500],**{'selected_share_'+n:round(v[0][i],8) for n,v in result.items()}) for i,c in enumerate(cells)])
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    x,y=np.array([(c[1],c[2]) for c in cells]).T
    keys=['baseline','canopy_100m','canopy_500m','district','area_split']
    marks=np.sum([result[k][0]>.5 for k in keys],axis=0)
    fig,ax=plt.subplots(figsize=(10,6))
    ax.scatter(x,y,s=2,c='#c8d0d3')
    for m,color,label in [(1,'#e18c33','Selected in some specifications'),(5,'#08796c','Selected in all five specifications')]:
        ix=(marks==5) if m==5 else ((marks>0)&(marks<5))
        if ix.any(): ax.scatter(x[ix],y[ix],s=6,c=color,label=label)
    ax.set_aspect('equal');ax.set_axis_off()
    ax.set_title('Rotterdam clean-air priorities\nResidential grid cells selected across five joint-burden specifications',loc='left')
    if (marks>0).any():ax.legend(loc='lower left',frameon=False)
    fig.text(.11,.08,'2024 NO₂ and canopy. CBS 2024 population and boundaries. CBS SES-WOA 2024 scores.',size=8)
    fig.text(.11,.055,'Grey includes unselected cells and cells with unavailable socioeconomic scores.',size=8)
    fig.savefig(outputs/'Rotterdam_priority_map.png',dpi=210,bbox_inches='tight')
    for row in summary:print(row)

if __name__=='__main__':
    gdal.UseExceptions()
    with tempfile.TemporaryDirectory() as tmp:
        run(Path(sys.argv[1] if len(sys.argv)>1 else 'upload'),Path(sys.argv[2] if len(sys.argv)>2 else 'output'),Path(tmp))
