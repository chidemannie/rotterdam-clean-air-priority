import argparse, csv, math
from pathlib import Path
import numpy as np
from osgeo import gdal,ogr,osr
gdal.UseExceptions()
parser = argparse.ArgumentParser(description='Summarise Rotterdam corridor buffers.')
parser.add_argument('no2_zip', type=Path)
parser.add_argument('canopy_tif', type=Path)
parser.add_argument('residential_grid_csv', type=Path)
parser.add_argument('--output', type=Path, default=Path('Rotterdam_Corridor_Empirical_Check.csv'))
args=parser.parse_args()
roads=ogr.Open(str(Path(__file__).parent.parent / 'reference_inputs' / 'NWB_rotterdam_roads.geojson'))
s=osr.SpatialReference();s.ImportFromEPSG(28992);s.SetAxisMappingStrategy(0)
rd={}
for f in roads.GetLayer():
 g=f.GetGeometryRef().Clone();g.TransformTo(s);rd[f['wvk_id']]=g
def joined(ids):
 g=ogr.Geometry(ogr.wkbMultiLineString)
 for i in ids:
  for line in rd[i]:g.AddGeometry(line)
 g.AssignSpatialReference(s);return g
nozip=args.no2_zip.resolve();notif=nozip.stem+'.tif'
rasters=[gdal.Open('/vsizip/'+str(Path(nozip).resolve())+'/'+notif),gdal.Open(str(args.canopy_tif))]
def sample(g,r,upper):
 t=r.GetSpatialRef();t.SetAxisMappingStrategy(0)
 g=g.Clone();g.TransformTo(t)
 x,dx,_,y,_,dy=r.GetGeoTransform(); xmin,xmax,ymin,ymax=g.GetEnvelope()
 i=math.floor((xmin-x)/dx);j=math.floor((ymax-y)/dy)
 ni=math.ceil((xmax-x)/dx)-i;nj=math.ceil((ymin-y)/dy)-j
 src=ogr.GetDriverByName('Memory').CreateDataSource('')
 l=src.CreateLayer('buffer',t);f=ogr.Feature(l.GetLayerDefn());f.SetGeometry(g);l.CreateFeature(f)
 mask=gdal.GetDriverByName('MEM').Create('',ni,nj,1,gdal.GDT_Byte)
 mask.SetGeoTransform((x+i*dx,dx,0,y+j*dy,0,dy));mask.SetProjection(r.GetProjection())
 gdal.RasterizeLayer(mask,[1],l,burn_values=[1])
 a=r.ReadAsArray(i,j,ni,nj)[mask.ReadAsArray()==1];valid=np.isfinite(a)&(a>=0)&(a<=upper)
 return round(float(a[valid].mean()),3),int(valid.sum()),len(a)
with args.residential_grid_csv.open(encoding='utf-8-sig') as f:
 cells=[(float(r['x']),float(r['y']),int(r['population'])) for r in csv.DictReader(f)]
rows=[]
for name,ids in [('Martinus Steijnstraat',[188269016]),('Kievitslaan approach',[601248282,601248283])]:
 line=joined(ids)
 for distance in (50,100,300):
  buf=line.Buffer(distance)
  x1,x2,y1,y2=buf.GetEnvelope()
  pop=0;count=0
  for x,y,w in cells:
   if x1<=x<=x2 and y1<=y<=y2:
    pt=ogr.Geometry(ogr.wkbPoint);pt.AddPoint_2D(x,y)
    if buf.Intersects(pt):pop+=w;count+=1
  n,nvalid,nt=sample(buf,rasters[0],1e6);c,cvalid,ct=sample(buf,rasters[1],100)
  rows.append(dict(corridor=name,nwb_link_ids='|'.join(map(str,ids)),buffer_m=distance,mean_modelled_no2_ug_m3=n,no2_valid_pixels=nvalid,no2_total_pixels=nt,mean_canopy_pct=c,canopy_valid_pixels=cvalid,canopy_total_pixels=ct,published_residents_in_rotterdam_grid_cells_within_buffer=pop,populated_grid_cells=count))
with args.output.open('w',newline='') as f:
 w=csv.DictWriter(f,fieldnames=rows[0]);w.writeheader();w.writerows(rows)
for r in rows:print(r)
