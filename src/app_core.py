"""Logique de l'application (sans Streamlit) : lecture/validation des fichiers déposés, rendu des cartes, scénarios."""
from __future__ import annotations

import io
import json

import geopandas as gpd
import numpy as np
import pandas as pd
from pyproj import Transformer
from rasterio.warp import calculate_default_transform, reproject, Resampling

from config import CRS_UTM, CRS_WGS84
from clean_listings import IMAR_MAP, TAPU_MAP
from features import IMAR_LEVELS, TAPU_LEVELS

TO_UTM = Transformer.from_crs(CRS_WGS84, CRS_UTM, always_xy=True)
TO_WGS = Transformer.from_crs(CRS_UTM, CRS_WGS84, always_xy=True)

ALIASES = {
    "lat": ["lat", "latitude", "enlem", "y_lat"],
    "lon": ["lon", "lng", "long", "longitude", "boylam", "x_lon"],
    "fiyat_tl": ["fiyat_tl", "fiyat", "price", "price_tl", "toplam_fiyat"],
    "unit_tl_m2": ["unit_tl_m2", "tl_m2", "birim_fiyat"],
    "m2": ["m2", "alan", "alan_m2", "area_m2", "metrekare"],
    "imar": ["imar_class", "imar_durumu", "imar"],
    "tapu": ["tapu_class", "tapu_durumu", "tapu"],
    "emsal": ["emsal", "kaks"],
    "gabari": ["gabari"],
    "ilan_tarihi": ["ilan_tarihi", "tarih", "date"],
}
UNIT_RANGE = (50, 200_000)
IMAR_LABELS_TR = {"konut": "Konut", "villa": "Villa", "ticari": "Ticari", "ticari_konut": "Ticari + Konut",
                  "sanayi": "Sanayi", "tarla": "Tarla", "bag_bahce": "Bağ & Bahçe"}
TAPU_LABELS_TR = {"mustakil": "Müstakil Tapu", "hisseli": "Hisseli Tapu", "kooperatif_hisseli": "Kooperatif Hisseli Tapu"}


# ------------------------------------------------------------------ dépôt de fichiers
def read_upload(name: str, data: bytes) -> pd.DataFrame:
    low = name.lower()
    if low.endswith((".geojson", ".json")):
        g = gpd.read_file(io.BytesIO(data))
        if g.crs is None:
            g = g.set_crs(CRS_WGS84)
        g = g.to_crs(CRS_WGS84)
        df = pd.DataFrame(g.drop(columns="geometry"))
        df["lat"], df["lon"] = g.geometry.y.values, g.geometry.x.values
        return df
    if low.endswith(".csv"):
        text = data.decode("utf-8-sig", errors="replace")
        sep = ";" if text.splitlines()[0].count(";") > text.splitlines()[0].count(",") else ","
        return pd.read_csv(io.StringIO(text), sep=sep, decimal="," if sep == ";" else ".")
    raise ValueError("Yalnızca .csv veya .geojson dosyaları kabul edilir.")


def _pick(df: pd.DataFrame, key: str):
    cols = {c.lower().strip(): c for c in df.columns}
    for a in ALIASES[key]:
        if a in cols:
            return df[cols[a]]
    return None


def _num(s):
    if s is None:
        return None
    if not pd.api.types.is_numeric_dtype(s):
        s = s.astype(str).str.replace(" ", "").str.replace("TL", "", case=False)
        s = s.where(~s.str.contains(r"^\d{1,3}(?:\.\d{3})+$"), s.str.replace(".", ""))   # 1.250.000 -> 1250000
        s = s.str.replace(",", ".")
    return pd.to_numeric(s, errors="coerce")


def _norm_class(s, mapping, levels):
    if s is None:
        return None
    lower = {k.lower(): v for k, v in mapping.items()}
    def f(v):
        if pd.isna(v):
            return np.nan
        t = str(v).strip()
        if t in levels:
            return t
        return mapping.get(t, lower.get(t.lower(), np.nan))
    return s.map(f)


def validate_upload(raw: pd.DataFrame, boundary_utm: gpd.GeoDataFrame, existing: pd.DataFrame | None = None):
    """Renvoie (lignes valides normalisées, rapport par ligne, erreurs bloquantes)."""
    errors = []
    lat, lon, m2 = _num(_pick(raw, "lat")), _num(_pick(raw, "lon")), _num(_pick(raw, "m2"))
    fiyat, unit = _num(_pick(raw, "fiyat_tl")), _num(_pick(raw, "unit_tl_m2"))
    imar = _norm_class(_pick(raw, "imar"), {**IMAR_MAP, **{v: k for k, v in IMAR_LABELS_TR.items()}}, IMAR_LEVELS)
    tapu = _norm_class(_pick(raw, "tapu"), {**TAPU_MAP, **{v: k for k, v in TAPU_LABELS_TR.items()}}, TAPU_LEVELS)
    if lat is None or lon is None:
        errors.append("Koordinat sütunları bulunamadı (lat/lon veya GeoJSON nokta geometrisi gerekli).")
    if m2 is None:
        errors.append("'m2' sütunu bulunamadı.")
    if fiyat is None and unit is None:
        errors.append("'fiyat_tl' veya 'unit_tl_m2' sütunu gerekli.")
    if imar is None:
        errors.append("'imar_durumu' (veya imar_class) sütunu gerekli.")
    if errors:
        return pd.DataFrame(), pd.DataFrame(), errors

    df = pd.DataFrame({"lat": lat, "lon": lon, "m2": m2, "imar_class": imar,
                       "tapu_class": tapu if tapu is not None else "mustakil",
                       "emsal": _num(_pick(raw, "emsal")), "gabari": _num(_pick(raw, "gabari"))})
    from_total = fiyat / m2 if fiyat is not None else pd.Series(np.nan, index=raw.index)
    df["unit_tl_m2"] = unit.fillna(from_total) if unit is not None else from_total
    d = _pick(raw, "ilan_tarihi")
    df["ilan_tarihi"] = d.astype(str) if d is not None else ""
    df["x"], df["y"] = TO_UTM.transform(df["lon"].values, df["lat"].values)

    poly = boundary_utm.geometry.union_all()
    inside = gpd.GeoSeries(gpd.points_from_xy(df["x"], df["y"]), crs=CRS_UTM).within(poly.buffer(500)).values
    reasons = [[] for _ in range(len(df))]
    for i, r in df.iterrows():
        if pd.isna(r.lat) or pd.isna(r.lon):
            reasons[i].append("koordinat geçersiz")
        elif not inside[i]:
            reasons[i].append("Sincan sınırı dışında")
        if pd.isna(r.m2) or r.m2 <= 0:
            reasons[i].append("m² geçersiz")
        if pd.isna(r.unit_tl_m2):
            reasons[i].append("fiyat geçersiz")
        elif not UNIT_RANGE[0] <= r.unit_tl_m2 <= UNIT_RANGE[1]:
            reasons[i].append(f"TL/m² şüpheli ({r.unit_tl_m2:,.0f})")
        if pd.isna(r.imar_class):
            reasons[i].append("imar tanınmadı")
        if pd.notna(r.emsal) and r.emsal > 5:
            reasons[i].append("emsal şüpheli (>5)")
    # doublons : dans le fichier et avec le jeu existant (< 15 m et même TL/m² à 1 % près)
    ref = existing[["x", "y", "unit_tl_m2"]].values if existing is not None and len(existing) else np.empty((0, 3))
    for i, r in df.iterrows():
        if reasons[i]:
            continue
        for j in range(i):
            if not reasons[j] and np.hypot(df.x[j] - r.x, df.y[j] - r.y) < 15 and abs(df.unit_tl_m2[j] / r.unit_tl_m2 - 1) < 0.01:
                reasons[i].append(f"dosya içinde tekrar (satır {j + 1})")
                break
        if len(ref):
            dist = np.hypot(ref[:, 0] - r.x, ref[:, 1] - r.y)
            if np.any((dist < 15) & (np.abs(ref[:, 2] / r.unit_tl_m2 - 1) < 0.01)):
                reasons[i].append("mevcut veri setinde zaten var")
    report = pd.DataFrame({"satır": np.arange(1, len(df) + 1), "enlem": df.lat.round(5), "boylam": df.lon.round(5),
                           "m2": df.m2, "TL/m²": df.unit_tl_m2.round(0), "imar": df.imar_class,
                           "durum": ["✓ geçerli" if not r else "✗ reddedildi" for r in reasons],
                           "neden": ["; ".join(r) for r in reasons]})
    valid = df[[not r for r in reasons]].reset_index(drop=True)
    return valid, report, []


# ------------------------------------------------------------------ cartes
def overlay_rgba(arr_utm: np.ndarray, grid: dict, cmap, norm):
    """Reprojette une grille UTM en Web Mercator et renvoie (image RGBA uint8, limites [[S, W], [N, E]])."""
    h, w = arr_utm.shape
    src_tr = grid["transform"]
    left, top = src_tr.c, src_tr.f
    right, bottom = left + w * src_tr.a, top + h * src_tr.e
    dst_tr, dw, dh = calculate_default_transform(CRS_UTM, "EPSG:3857", w, h, left, bottom, right, top)
    dst = np.full((dh, dw), np.nan, dtype="float32")
    reproject(arr_utm.astype("float32"), dst, src_transform=src_tr, src_crs=CRS_UTM, dst_transform=dst_tr,
              dst_crs="EPSG:3857", resampling=Resampling.nearest, src_nodata=np.nan, dst_nodata=np.nan)
    rgba = (cmap(norm(np.ma.masked_invalid(dst))) * 255).astype("uint8")
    rgba[..., 3] = np.where(np.isfinite(dst), 200, 0)
    to_ll = Transformer.from_crs("EPSG:3857", CRS_WGS84, always_xy=True)
    w_lon, s_lat = to_ll.transform(dst_tr.c, dst_tr.f + dh * dst_tr.e)
    e_lon, n_lat = to_ll.transform(dst_tr.c + dw * dst_tr.a, dst_tr.f)
    return rgba, [[s_lat, w_lon], [n_lat, e_lon]]


def scenario_summary(base: np.ndarray, scen: np.ndarray, grid: dict, site_xy=None) -> pd.DataFrame:
    change = (scen / base - 1) * 100
    rows = [("Tüm Sincan", np.nanmean(change), np.nanmax(change))]
    if site_xy is not None:
        d = np.hypot(grid["x"] - site_xy[0], grid["y"] - site_xy[1])
        for r in (500, 1000, 2000, 5000):
            m = d <= r
            if m.any():
                rows.append((f"≤ {r:,} m".replace(",", "."), np.nanmean(change[m]), np.nanmax(change[m])))
    return pd.DataFrame(rows, columns=["bölge", "ortalama değişim %", "en yüksek değişim %"]).round(2)


def registry_table(models_dir) -> pd.DataFrame:
    reg = json.loads((models_dir / "registry.json").read_text())
    rows = [{"versiyon": v["version"], "tarih": v["trained_at"], "model": v["best_model"], "n": v["n_train"],
             "R² (mekânsal CV)": v["spatial_cv"]["R2"], "RMSE TL/m²": round(v["spatial_cv"]["RMSE_TL_m2"]),
             "not": v.get("note", ""), "güncel": "●" if v["version"] == reg["current"] else ""}
            for v in reg["versions"]]
    return pd.DataFrame(rows)


VAR_TR = {
    "m2": "Alan (m²)", "log_m2": "log(alan)", "emsal": "Emsal", "gabari": "Gabari", "gabari_serbest": "Gabari serbest",
    "hobi_bahcesi": "Hobi bahçesi", "yapi_fiyata_dahil": "Yapı fiyata dahil",
    **{f"imar_{k}": f"İmar: {v}" for k, v in IMAR_LABELS_TR.items()},
    **{f"tapu_{k}": f"Tapu: {v}" for k, v in TAPU_LABELS_TR.items()},
    "ndvi_300": "NDVI (300 m)", "ndbi_300": "NDBI (300 m)", "mndwi_300": "MNDWI (300 m)", "viirs_rad": "Gece ışığı (VIIRS)",
    "elevation_m": "Yükseklik", "slope_deg": "Eğim", "built_frac_300": "Yapılaşma oranı (WorldCover)",
    "crop_frac_300": "Tarım oranı", "green_frac_300": "Yeşil alan oranı", "ghsl_built_300": "Yapılaşma (GHSL 2020)",
    "ghsl_change_300": "Yapılaşma artışı 2010–2020", "dist_main_road_m": "Ana yola uzaklık",
    "dist_rail_station_m": "Raylı sistem istasyonuna uzaklık", "dist_bus_stop_m": "Otobüs durağına uzaklık",
    "dist_school_m": "Okula uzaklık", "dist_hospital_m": "Hastaneye uzaklık", "dist_park_m": "Parka uzaklık",
    "dist_water_m": "Su kaynağına uzaklık", "dist_industrial_m": "Sanayi alanına uzaklık", "dist_mall_m": "AVM'ye uzaklık",
    "dist_sincan_center_m": "Sincan merkezine uzaklık", "dist_kizilay_m": "Kızılay'a uzaklık",
    "n_bus_stops_500m": "500 m içindeki durak sayısı",
}


def rgb_overlay(path, factor: int = 3):
    """Sentinel-2 RGB (8 bit, UTM) -> image RGBA en Web Mercator pour un fond de carte hors ligne."""
    import rasterio
    with rasterio.open(path) as src:
        h, w = src.height // factor, src.width // factor
        data = src.read(out_shape=(3, h, w), resampling=Resampling.average)
        tr = src.transform * src.transform.scale(src.width / w, src.height / h)
        left, top = tr.c, tr.f
        right, bottom = left + w * tr.a, top + h * tr.e
        dst_tr, dw, dh = calculate_default_transform(src.crs, "EPSG:3857", w, h, left, bottom, right, top)
        out = np.zeros((3, dh, dw), dtype="uint8")
        for i in range(3):
            reproject(data[i], out[i], src_transform=tr, src_crs=src.crs, dst_transform=dst_tr, dst_crs="EPSG:3857",
                      resampling=Resampling.nearest, src_nodata=0, dst_nodata=0)
    rgba = np.dstack([out[0], out[1], out[2], np.where(out.sum(axis=0) > 0, 255, 0)]).astype("uint8")
    to_ll = Transformer.from_crs("EPSG:3857", CRS_WGS84, always_xy=True)
    w_lon, s_lat = to_ll.transform(dst_tr.c, dst_tr.f + dh * dst_tr.e)
    e_lon, n_lat = to_ll.transform(dst_tr.c + dw * dst_tr.a, dst_tr.f)
    return rgba, [[s_lat, w_lon], [n_lat, e_lon]]
