"""Étape 6 — Prédiction : points (annonce / clic), contrôle du juste prix, grille ~30 m et indice de prix (médiane = 100).

python predict.py              -> outputs/pred_tl_m2_30m.tif, outputs/price_index_30m.tif, figures
python predict.py --synthetic  -> test sur les couches synthétiques
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

import geopandas as gpd
import joblib
import numpy as np
import pandas as pd
import rasterio
from rasterio.features import geometry_mask
from rasterio.transform import from_origin

from config import CRS_UTM, DATA, LAYERS, MODELS, OUTPUTS
from features import FeatureBuilder, reference_frame
from model_io import load_bundle_file

FAIR_TOL = 0.15        # ±15 % : ucuz / makul / pahalı


# ------------------------------------------------------------------ modèle
def load_bundle(models_dir: Path = MODELS, version: str | None = None) -> dict:
    reg = json.loads((models_dir / "registry.json").read_text())
    version = version or reg["current"]
    entry = next(v for v in reg["versions"] if v["version"] == version)
    return load_bundle_file(models_dir / entry["file"])


def predict_tl_m2(bundle: dict, X: pd.DataFrame) -> np.ndarray:
    return np.exp(bundle["model"].predict(X[bundle["features"]]))


def interval(bundle: dict, pred: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Intervalle empirique 10–90 % issu des résidus hors bloc (validation croisée spatiale)."""
    q = bundle["resid_q"]
    return pred * np.exp(q[0.1] if 0.1 in q else q["0.1"]), pred * np.exp(q[0.9] if 0.9 in q else q["0.9"])


def fair_price(asking_tl_m2: float, predicted_tl_m2: float, tol: float = FAIR_TOL) -> tuple[str, float]:
    gap = asking_tl_m2 / predicted_tl_m2 - 1
    label = "ucuz" if gap < -tol else "pahalı" if gap > tol else "makul"
    return label, gap


# ------------------------------------------------------------------ grille
def load_boundary(layers_dir: Path = LAYERS) -> gpd.GeoDataFrame:
    return gpd.read_file(layers_dir / "sincan_boundary.geojson").to_crs(CRS_UTM)


def make_grid(boundary: gpd.GeoDataFrame, step: float) -> dict:
    xmin, ymin, xmax, ymax = boundary.total_bounds
    xmin, ymax = np.floor(xmin / step) * step, np.ceil(ymax / step) * step
    w, h = int(np.ceil((xmax - xmin) / step)), int(np.ceil((ymax - ymin) / step))
    tr = from_origin(xmin, ymax, step, step)
    inside = geometry_mask(boundary.geometry, out_shape=(h, w), transform=tr, invert=True)
    rows, cols = np.nonzero(inside)
    x = xmin + (cols + 0.5) * step
    y = ymax - (rows + 0.5) * step
    return {"x": x, "y": y, "rows": rows, "cols": cols, "shape": (h, w), "transform": tr, "step": step}


def predict_grid(bundle: dict, fb: FeatureBuilder, grid: dict, scenario: dict | None = None,
                 ref: dict | None = None) -> np.ndarray:
    """Prix prédit (TL/m²) d'une parcelle de référence dans chaque cellule. NaN hors données."""
    X = fb.build(reference_frame(grid["x"], grid["y"], **(ref or {})), scenario)
    pred = predict_tl_m2(bundle, X)
    rs_missing = X[[c for c in bundle["features"] if c in fb.raster.names]].isna().all(axis=1).values
    pred[rs_missing] = np.nan
    return pred


def to_raster(grid: dict, values: np.ndarray) -> np.ndarray:
    arr = np.full(grid["shape"], np.nan, dtype="float32")
    arr[grid["rows"], grid["cols"]] = values
    return arr


def write_tif(path: Path, arr: np.ndarray, grid: dict, description: str):
    with rasterio.open(path, "w", driver="GTiff", width=arr.shape[1], height=arr.shape[0], count=1,
                       dtype="float32", crs=CRS_UTM, transform=grid["transform"], nodata=-9999,
                       compress="deflate", predictor=3, tiled=True) as dst:
        dst.write(np.where(np.isnan(arr), -9999, arr).astype("float32"), 1)
        dst.set_band_description(1, description)


def price_index(pred: np.ndarray) -> tuple[np.ndarray, float]:
    med = float(np.nanmedian(pred))
    return pred / med * 100, med


# ------------------------------------------------------------------ figures
def plot_maps(pred_arr, idx_arr, grid, boundary, vp, fig_path, title_suffix=""):
    import matplotlib.pyplot as plt
    from matplotlib.colors import LogNorm, TwoSlopeNorm
    h, w = grid["shape"]
    x0, y0, s = grid["transform"].c, grid["transform"].f, grid["step"]
    ext = [x0 / 1000, (x0 + w * s) / 1000, (y0 - h * s) / 1000, y0 / 1000]
    fig, axes = plt.subplots(1, 2, figsize=(13, 7.5))
    im = axes[0].imshow(pred_arr, extent=ext, cmap="viridis", norm=LogNorm(np.nanpercentile(pred_arr, 2), np.nanpercentile(pred_arr, 98)))
    fig.colorbar(im, ax=axes[0], shrink=0.7, label="TL/m² (log ölçek)")
    axes[0].set_title("Tahmini birim değer — referans parsel" + title_suffix)
    vmax = max(np.nanpercentile(idx_arr, 98), 101)
    im2 = axes[1].imshow(idx_arr, extent=ext, cmap="RdYlBu_r", norm=TwoSlopeNorm(100, max(np.nanpercentile(idx_arr, 2), 1), vmax))
    cb = fig.colorbar(im2, ax=axes[1], shrink=0.7, label="endeks (medyan = 100)")
    cb.set_ticks([t for t in (25, 50, 100, 200, 300, 400, 500) if im2.norm.vmin <= t <= im2.norm.vmax])
    axes[1].set_title("Arsa fiyat endeksi (Sincan medyanı = 100)")
    for ax in axes:
        b = boundary.geometry.boundary.iloc[0]
        for line in getattr(b, "geoms", [b]):
            xs, ys = line.xy
            ax.plot(np.array(xs) / 1000, np.array(ys) / 1000, color="black", lw=0.6)
        ax.scatter(vp["x"] / 1000, vp["y"] / 1000, s=8, c="white", edgecolors="black", linewidths=0.4, label="ilanlar")
        ax.set_xlabel("x (km, UTM 36N)"); ax.set_ylabel("y (km, UTM 36N)")
    axes[0].legend(loc="lower right", fontsize=8)
    fig.tight_layout(); fig.savefig(fig_path, dpi=150); plt.close(fig)


def main(synthetic: bool, step: float):
    layers = DATA / "layers_synthetic" if synthetic else LAYERS
    out = OUTPUTS / ("synthetic_test" if synthetic else "")
    mdir = MODELS / ("synthetic_test" if synthetic else "")
    bundle = load_bundle(mdir)
    fb = FeatureBuilder.load(layers / "sincan_features_30m.tif", layers / "sincan_osm.gpkg")
    boundary = load_boundary(layers)
    grid = make_grid(boundary, step)
    pred = predict_grid(bundle, fb, grid)
    idx, med = price_index(pred)
    pred_arr, idx_arr = to_raster(grid, pred), to_raster(grid, idx)
    tag = f"{int(step)}m"
    write_tif(out / f"pred_tl_m2_{tag}.tif", pred_arr, grid, "predicted TL/m2, reference parcel")
    write_tif(out / f"price_index_{tag}.tif", idx_arr, grid, "price index, median = 100")
    vp = gpd.read_file(DATA / "processed" / "value_points.gpkg", layer="value_points")
    plot_maps(pred_arr, idx_arr, grid, boundary, vp, out / "figures" / f"grid_maps_{tag}.png",
              f" ({bundle['model_name']} {bundle['version']})")
    print(f"Grille {tag} : {np.isfinite(pred).sum():,} cellules | médiane {med:,.0f} TL/m² | "
          f"P5–P95 {np.nanpercentile(pred, 5):,.0f}–{np.nanpercentile(pred, 95):,.0f}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--synthetic", action="store_true")
    ap.add_argument("--step", type=float, default=30)
    a = ap.parse_args()
    main(a.synthetic, a.step)
