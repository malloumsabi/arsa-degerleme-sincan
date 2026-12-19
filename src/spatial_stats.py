"""Étape 4 (fin) — Autocorrélation spatiale de la valeur foncière : Global Moran's I + LISA.

Entrée  : data/processed/value_points.gpkg
Sorties : outputs/moran_global.json, outputs/figures/lisa_map.png, outputs/figures/moran_scatter.png
"""
import json

import geopandas as gpd
import matplotlib.pyplot as plt
import numpy as np
from esda.moran import Moran, Moran_Local
from libpysal.weights import KNN

from config import PROCESSED, OUTPUTS, CRS_UTM

K = 6            # voisins les plus proches
PERMS = 9999     # permutations pour la pseudo p-valeur
ALPHA = 0.05


def main():
    gdf = gpd.read_file(PROCESSED / "value_points.gpkg", layer="value_points").to_crs(CRS_UTM)
    gdf = gdf[gdf["exclude"] == 0].reset_index(drop=True)
    y = np.log(gdf["unit_tl_m2"].values)          # log : distribution très asymétrique

    w = KNN.from_dataframe(gdf, k=K)
    w.transform = "r"

    np.random.seed(42)                      # pseudo p-valeur reproductible
    mi = Moran(y, w, permutations=PERMS)
    res = {"n": int(len(y)), "k_neighbours": K, "variable": "log(unit_tl_m2)",
           "moran_I": round(float(mi.I), 4), "expected_I": round(float(mi.EI), 4),
           "z_score": round(float(mi.z_sim), 3), "p_value_sim": float(mi.p_sim)}
    (OUTPUTS / "moran_global.json").write_text(json.dumps(res, indent=2))
    print("Global Moran's I :", res)

    lisa = Moran_Local(y, w, permutations=PERMS, seed=42)
    labels = {1: "HH (yüksek–yüksek)", 2: "LH (düşük–yüksek)", 3: "LL (düşük–düşük)", 4: "HL (yüksek–düşük)"}
    sig = lisa.p_sim < ALPHA
    gdf["lisa_cluster"] = np.where(sig, [labels[q] for q in lisa.q], "Anlamlı değil")
    gdf["lisa_p"] = lisa.p_sim
    gdf[["point_id", "unit_tl_m2", "lisa_cluster", "lisa_p", "geometry"]].to_file(
        PROCESSED / "value_points.gpkg", layer="lisa", driver="GPKG")
    print(gdf["lisa_cluster"].value_counts().to_string())

    figs = OUTPUTS / "figures"
    figs.mkdir(exist_ok=True)
    colors = {"HH (yüksek–yüksek)": "#d7191c", "LL (düşük–düşük)": "#2c7bb6",
              "HL (yüksek–düşük)": "#fdae61", "LH (düşük–yüksek)": "#abd9e9", "Anlamlı değil": "#bdbdbd"}
    from matplotlib.ticker import FuncFormatter
    fig, ax = plt.subplots(figsize=(9, 7))
    for lab, sub in gdf.groupby("lisa_cluster"):
        sub.plot(ax=ax, color=colors[lab], markersize=60, edgecolor="black", linewidth=0.4, label=lab)
    ax.set_title(f"LISA — log(TL/m²), k={K}, p<{ALPHA}\nGlobal Moran's I = {mi.I:.3f} (p = {mi.p_sim:.4f})")
    ax.legend(loc="upper left", bbox_to_anchor=(1.02, 1), fontsize=8, frameon=False)
    km = FuncFormatter(lambda v, _: f"{v / 1000:.0f}")
    ax.xaxis.set_major_formatter(km); ax.yaxis.set_major_formatter(km)
    ax.set_xlabel("x (km, UTM 36N)"); ax.set_ylabel("y (km, UTM 36N)")
    fig.tight_layout(); fig.savefig(figs / "lisa_map.png", dpi=150); plt.close(fig)

    lag = w.sparse @ y
    fig, ax = plt.subplots(figsize=(5.5, 5))
    ax.scatter(y - y.mean(), lag - y.mean(), s=25)
    b = np.polyfit(y - y.mean(), lag - y.mean(), 1)
    xs = np.linspace((y - y.mean()).min(), (y - y.mean()).max(), 10)
    ax.plot(xs, b[0] * xs + b[1], color="red")
    ax.axhline(0, color="grey", lw=0.5); ax.axvline(0, color="grey", lw=0.5)
    ax.set_xlabel("log(TL/m²), merkezlenmiş"); ax.set_ylabel("Mekânsal gecikme (komşuların ortalaması)")
    ax.set_title(f"Moran saçılım grafiği (I = {mi.I:.3f})")
    fig.tight_layout(); fig.savefig(figs / "moran_scatter.png", dpi=150); plt.close(fig)


if __name__ == "__main__":
    main()
