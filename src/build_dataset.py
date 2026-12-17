"""Étape 4 — Jeu de données de régression.

python build_dataset.py              -> couches réelles (data/layers/)
python build_dataset.py --synthetic  -> couches de test (data/layers_synthetic/), sorties suffixées _SYNTHETIC
"""
import argparse
import json

import geopandas as gpd
import pandas as pd

from config import DATA, LAYERS, PRIVATE, PROCESSED
import data_dictionary
from features import FeatureBuilder, feature_columns


def main(synthetic: bool = False):
    layers = DATA / "layers_synthetic" if synthetic else LAYERS
    suffix = "_SYNTHETIC" if synthetic else ""
    fb = FeatureBuilder.load(layers / "sincan_features_30m.tif", layers / "sincan_osm.gpkg")

    vp = gpd.read_file(PROCESSED / "value_points.gpkg", layer="value_points")
    vp = vp[vp["exclude"] == 0].reset_index(drop=True)
    X = fb.build(vp)

    base = pd.DataFrame({"ilan_no": vp["point_id"], "lat": vp["latitude"], "lon": vp["longitude"],
                         "x": vp["x"], "y": vp["y"], "unit_tl_m2": vp["unit_tl_m2"].round(2),
                         "ilan_tarihi": vp["ilan_tarihi"], "mahalle": vp["mahalle"]})
    ds = pd.concat([base, X], axis=1)
    ds.to_csv((DATA / "layers_synthetic" if synthetic else PROCESSED) / f"regression_dataset{suffix}.csv", index=False)

    # version privée : même table + vrai numéro d'annonce (annexe du rapport)
    priv = pd.read_csv(PRIVATE / "value_points_private.csv", usecols=["point_id", "ilan_no", "url"])
    ds.rename(columns={"ilan_no": "point_id"}).merge(priv, on="point_id").to_csv(
        PRIVATE / f"regression_dataset_private{suffix}.csv", index=False)

    meta_path = layers / "layers_meta.json"
    meta = json.loads(meta_path.read_text()) if meta_path.exists() else {}
    data_dictionary.write(osm_date=meta.get("osm_date", "à compléter"))

    miss = X.isna().mean().round(2)
    print(f"regression_dataset{suffix}.csv : {ds.shape[0]} lignes × {len(feature_columns())} variables")
    print("Taux de valeurs manquantes > 0 :", miss[miss > 0].to_dict())


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--synthetic", action="store_true")
    main(ap.parse_args().synthetic)
