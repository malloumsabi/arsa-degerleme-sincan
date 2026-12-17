"""Calcul des variables explicatives — une seule fonction pour l'entraînement, la grille et l'application.

Trois familles de variables :
  1. Annonce   : m², zonage (imar), emsal, gabari, type de titre (tapu), drapeaux de contrôle.
  2. Télédétection (GEE, export unique) : bandes de data/layers/sincan_features_30m.tif.
  3. OSM : distances euclidiennes (m) aux équipements + nombre d'arrêts de bus à 500 m,
     calculées en vecteur (EPSG:32636) à partir de data/layers/sincan_osm.gpkg.

Rien n'appelle GEE ni une API externe : tout est lu dans data/layers/ (exigence « self-contained »).
Les scénarios (nouveau métro, nouveau parc, emsal modifié) passent par le paramètre `scenario`.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
import pandas as pd
import geopandas as gpd
import rasterio
from shapely import STRtree, points as make_points

from config import LAYERS, CRS_UTM

RASTER_PATH = LAYERS / "sincan_features_30m.tif"
OSM_PATH = LAYERS / "sincan_osm.gpkg"
NODATA = -9999.0

# Ordre exact des bandes exportées par gee/01_sincan_gee.js
RS_BANDS = ["ndvi_300", "ndbi_300", "mndwi_300", "viirs_rad", "elevation_m", "slope_deg", "lc_class",
            "built_frac_300", "crop_frac_300", "green_frac_300", "ghsl_built_300", "ghsl_change_300"]
RS_FACTORS = dict(zip(RS_BANDS, [10000, 10000, 10000, 100, 1, 100, 1, 10000, 10000, 10000, 10000, 10000]))
RS_USED = [b for b in RS_BANDS if b != "lc_class"]      # lc_class est catégoriel ; les fractions le résument

# couche OSM -> nom de la variable de distance
OSM_DIST = {
    "main_roads": "dist_main_road_m", "rail_stations": "dist_rail_station_m",
    "bus_stops": "dist_bus_stop_m", "schools": "dist_school_m", "hospitals": "dist_hospital_m",
    "parks": "dist_park_m", "water": "dist_water_m", "industrial": "dist_industrial_m",
    "malls": "dist_mall_m",
}
CENTRES = {"sincan_merkez": "dist_sincan_center_m", "ankara_kizilay": "dist_kizilay_m"}
BUS_RADIUS = 500.0

IMAR_LEVELS = ["konut", "villa", "ticari", "ticari_konut", "sanayi", "tarla", "bag_bahce"]
TAPU_LEVELS = ["mustakil", "hisseli", "kooperatif_hisseli"]
LISTING_NUM = ["m2", "log_m2", "emsal", "gabari", "gabari_serbest", "hobi_bahcesi", "yapi_fiyata_dahil"]

# Parcelle de référence (carte en grille, indice de prix) : modifiable dans l'application
REFERENCE_PARCEL = {"m2": 500.0, "imar_class": "konut", "emsal": np.nan, "gabari": np.nan,
                    "gabari_serbest": 0, "tapu_class": "mustakil", "hobi_bahcesi": 0, "yapi_fiyata_dahil": 0}


def feature_columns() -> list[str]:
    return (LISTING_NUM + [f"imar_{c}" for c in IMAR_LEVELS] + [f"tapu_{c}" for c in TAPU_LEVELS]
            + RS_USED + list(OSM_DIST.values()) + list(CENTRES.values()) + ["n_bus_stops_500m"])


# ---------------------------------------------------------------- 1. annonce
def listing_features(df: pd.DataFrame) -> pd.DataFrame:
    def col(name, default):
        return df[name] if name in df.columns else pd.Series(default, index=df.index)

    out = pd.DataFrame(index=df.index)
    out["m2"] = pd.to_numeric(df["m2"], errors="coerce")
    out["log_m2"] = np.log(out["m2"])
    for c in ["emsal", "gabari"]:
        out[c] = pd.to_numeric(col(c, np.nan), errors="coerce")
    for c in ["gabari_serbest", "hobi_bahcesi", "yapi_fiyata_dahil"]:
        out[c] = pd.to_numeric(col(c, 0), errors="coerce").fillna(0).astype(int)
    imar = col("imar_class", "konut").fillna("konut").astype(str)
    tapu = col("tapu_class", "mustakil").fillna("mustakil").astype(str)
    for c in IMAR_LEVELS:
        out[f"imar_{c}"] = (imar == c).astype(int)
    for c in TAPU_LEVELS:
        out[f"tapu_{c}"] = (tapu == c).astype(int)
    return out


# ---------------------------------------------------------------- 2. télédétection
@dataclass
class RasterStack:
    data: np.ndarray            # (bandes, lignes, colonnes) float32, NaN = pas de donnée
    transform: object
    names: list[str]

    @classmethod
    def load(cls, path: Path = RASTER_PATH) -> "RasterStack":
        with rasterio.open(path) as src:
            if src.crs is None or src.crs.to_string() != CRS_UTM:
                raise ValueError(f"{path.name} doit être en {CRS_UTM}, trouvé {src.crs}")
            raw = src.read()
            names = list(src.descriptions) if all(src.descriptions) else RS_BANDS[: src.count]
            arr = raw.astype("float32")
            nodata = {src.nodata, NODATA, -32768.0} - {None}
            arr[np.isin(raw, list(nodata))] = np.nan
            arr[:, (raw == 0).all(axis=0)] = np.nan          # hors zone d'étude : GEE écrit 0 dans toutes les bandes
            if np.issubdtype(raw.dtype, np.integer):       # export GEE en Int16 : valeur × facteur
                for i, n in enumerate(names):
                    arr[i] /= RS_FACTORS.get(n, 1)
            return cls(arr, src.transform, names)

    def sample(self, x: np.ndarray, y: np.ndarray) -> pd.DataFrame:
        inv = ~self.transform
        col, row = inv * (np.asarray(x, float), np.asarray(y, float))
        row, col = np.floor(row).astype(int), np.floor(col).astype(int)
        ok = (row >= 0) & (row < self.data.shape[1]) & (col >= 0) & (col < self.data.shape[2])
        vals = np.full((len(row), self.data.shape[0]), np.nan, dtype="float32")
        vals[ok] = self.data[:, row[ok], col[ok]].T
        return pd.DataFrame(vals, columns=self.names)


# ---------------------------------------------------------------- 3. OSM
@dataclass
class OsmIndex:
    trees: dict[str, STRtree] = field(default_factory=dict)
    geoms: dict[str, np.ndarray] = field(default_factory=dict)

    @classmethod
    def load(cls, path: Path = OSM_PATH) -> "OsmIndex":
        idx = cls()
        import pyogrio
        available = set(pyogrio.list_layers(path)[:, 0])
        for layer in list(OSM_DIST) + ["centres"]:
            if layer not in available:
                raise ValueError(f"Couche OSM manquante : {layer}")
            g = gpd.read_file(path, layer=layer).to_crs(CRS_UTM)
            if layer == "centres":
                for name in CENTRES:
                    sub = g[g["name"] == name].geometry.values
                    if len(sub) == 0:
                        raise ValueError(f"Centre manquant dans la couche centres : {name}")
                    idx.geoms[name] = np.asarray(sub)
            else:
                idx.geoms[layer] = np.asarray(g.geometry[~g.geometry.is_empty].values)
        idx.trees = {k: STRtree(v) for k, v in idx.geoms.items() if len(v)}
        return idx

    def with_additions(self, additions: dict[str, list]) -> "OsmIndex":
        """Copie de l'index avec des objets ajoutés (scénario : nouvelle station, nouveau parc…)."""
        new = OsmIndex(geoms=dict(self.geoms))
        for layer, extra in (additions or {}).items():
            new.geoms[layer] = np.concatenate([new.geoms.get(layer, np.empty(0, object)), np.asarray(extra, object)])
        new.trees = {k: (STRtree(v) if k in (additions or {}) else self.trees.get(k)) for k, v in new.geoms.items() if len(v)}
        return new

    def nearest_distance(self, layer: str, pts: np.ndarray) -> np.ndarray:
        tree = self.trees.get(layer)
        if tree is None:
            return np.full(len(pts), np.nan)
        (src, _), dist = tree.query_nearest(pts, return_distance=True, all_matches=False)
        out = np.full(len(pts), np.nan)
        out[src] = dist
        return out

    def count_within(self, layer: str, pts: np.ndarray, radius: float) -> np.ndarray:
        tree = self.trees.get(layer)
        if tree is None:
            return np.zeros(len(pts), dtype=int)
        src, _ = tree.query(pts, predicate="dwithin", distance=radius)
        return np.bincount(src, minlength=len(pts))

    def features(self, x: np.ndarray, y: np.ndarray, chunk: int = 200_000) -> pd.DataFrame:
        parts = []
        for s in range(0, len(x), chunk):
            pts = make_points(np.asarray(x[s:s + chunk], float), np.asarray(y[s:s + chunk], float))
            d = {var: self.nearest_distance(layer, pts) for layer, var in OSM_DIST.items()}
            d.update({var: self.nearest_distance(name, pts) for name, var in CENTRES.items()})
            d["n_bus_stops_500m"] = self.count_within("bus_stops", pts, BUS_RADIUS)
            parts.append(pd.DataFrame(d))
        return pd.concat(parts, ignore_index=True).astype("float32")


# ---------------------------------------------------------------- assemblage
@dataclass
class FeatureBuilder:
    raster: RasterStack
    osm: OsmIndex

    @classmethod
    def load(cls, raster_path: Path = RASTER_PATH, osm_path: Path = OSM_PATH) -> "FeatureBuilder":
        return cls(RasterStack.load(raster_path), OsmIndex.load(osm_path))

    def location_features(self, x, y, scenario: dict | None = None) -> pd.DataFrame:
        osm = self.osm.with_additions(scenario.get("osm_additions")) if scenario else self.osm
        rs = self.raster.sample(x, y)
        missing = [b for b in RS_USED if b not in rs.columns]
        if missing:
            raise ValueError(f"Bandes absentes du raster : {missing}")
        return pd.concat([rs[RS_USED].reset_index(drop=True), osm.features(np.asarray(x), np.asarray(y))], axis=1)

    def build(self, df: pd.DataFrame, scenario: dict | None = None) -> pd.DataFrame:
        """df doit contenir x, y (EPSG:32636) et les colonnes d'annonce. Renvoie la matrice X ordonnée."""
        lst = listing_features(df).reset_index(drop=True)
        if scenario and scenario.get("emsal") is not None:
            lst["emsal"] = float(scenario["emsal"])
        loc = self.location_features(df["x"].values, df["y"].values, scenario)
        X = pd.concat([lst, loc], axis=1)
        return X[feature_columns()]


def reference_frame(x, y, **overrides) -> pd.DataFrame:
    ref = {**REFERENCE_PARCEL, **overrides}
    n = len(x)
    df = pd.DataFrame({k: [v] * n for k, v in ref.items()})
    df["x"], df["y"] = np.asarray(x), np.asarray(y)
    return df
