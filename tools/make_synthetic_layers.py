"""Couches SYNTHÉTIQUES pour tester le pipeline avant l'arrivée des vraies données GEE / OSM.
Écrit dans data/layers_synthetic/ (jamais utilisé pour les résultats du rapport)."""
import sys
from pathlib import Path
import numpy as np, geopandas as gpd, rasterio
from rasterio.transform import from_origin
from shapely.geometry import Point, LineString, box
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from config import DATA, PROCESSED, CRS_UTM
from features import RS_BANDS, OSM_DIST

out = DATA / "layers_synthetic"; out.mkdir(exist_ok=True)
rng = np.random.default_rng(0)
vp = gpd.read_file(PROCESSED / "value_points.gpkg", layer="value_points").to_crs(CRS_UTM)
xmin, ymin, xmax, ymax = vp.total_bounds + np.array([-5000, -5000, 5000, 5000])
res = 30
w, h = int((xmax - xmin) / res), int((ymax - ymin) / res)
tr = from_origin(xmin, ymax, res, res)
yy, xx = np.mgrid[0:h, 0:w].astype("float32")
bands = []
for i, name in enumerate(RS_BANDS):
    f = np.sin(xx / (150 + 40 * i)) + np.cos(yy / (200 + 30 * i)) + 0.1 * rng.standard_normal((h, w)).astype("float32")
    if name == "lc_class":
        f = np.where(f > 0, 50, 40).astype("float32")
    bands.append(f.astype("float32"))
arr = np.stack(bands)
arr[:, :5, :5] = -9999
with rasterio.open(out / "sincan_features_30m.tif", "w", driver="GTiff", width=w, height=h, count=len(RS_BANDS),
                   dtype="float32", crs=CRS_UTM, transform=tr, nodata=-9999, compress="deflate") as dst:
    dst.write(arr)
    for i, n in enumerate(RS_BANDS, 1):
        dst.set_band_description(i, n)

def rand_pts(n):
    return [Point(rng.uniform(xmin, xmax), rng.uniform(ymin, ymax)) for _ in range(n)]
gpkg = out / "sincan_osm.gpkg"
for layer in OSM_DIST:
    if layer in ("main_roads", "water"):
        geoms = [LineString([(rng.uniform(xmin, xmax), rng.uniform(ymin, ymax)) for _ in range(3)]) for _ in range(15)]
    else:
        geoms = rand_pts({"bus_stops": 400, "schools": 60}.get(layer, 20))
    gpd.GeoDataFrame({"name": [f"{layer}_{i}" for i in range(len(geoms))]}, geometry=geoms, crs=CRS_UTM).to_file(gpkg, layer=layer, driver="GPKG")
gpd.GeoDataFrame({"name": ["sincan_merkez", "ankara_kizilay"]},
                 geometry=[Point(455000, 4422000), Point(484000, 4419000)], crs=CRS_UTM).to_file(gpkg, layer="centres", driver="GPKG")
bnd = box(xmin + 5000, ymin + 5000, xmax - 5000, ymax - 5000)
gpd.GeoDataFrame({"display_name": ["SYNTHETIC"]}, geometry=[bnd], crs=CRS_UTM).to_file(gpkg, layer="boundary", driver="GPKG")
gpd.GeoDataFrame({"name": ["SYNTHETIC"]}, geometry=[bnd], crs=CRS_UTM).to_crs(4326).to_file(out / "sincan_boundary.geojson", driver="GeoJSON")
print("raster", arr.shape, "->", out)
