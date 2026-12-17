"""Étape 2 — Nettoyage des annonces et création de la couche de points `value_points`.

Entrée  : data/private/ilanlar_export.tsv  (export du tableau de collecte)
          data/private/manual_review.csv   (décisions de contrôle manuel)
Sorties : data/private/value_points_private.csv   (complet : İlan No, URL, Ada/Parsel -> annexe privée)
          data/processed/value_points.csv / .geojson / .gpkg / shp/value_points.shp (public)
"""
import numpy as np
import pandas as pd
import geopandas as gpd

from config import PRIVATE, PROCESSED, CRS_WGS84, CRS_UTM

IMAR_MAP = {
    "Konut": "konut", "Villa": "villa", "Toplu Konut": "konut",
    "Ticari": "ticari", "Ticari + Konut": "ticari_konut",
    "Sanayi": "sanayi", "Depo & Antrepo": "sanayi",
    "Tarla": "tarla", "Bağ & Bahçe": "bag_bahce",
}
TAPU_MAP = {
    "Müstakil Tapu": "mustakil", "Hisseli Tapu": "hisseli",
    "Kooperatif Hisseli Tapu": "kooperatif_hisseli",
    "Tahsis Tapu": "tahsis", "Zilliyet": "zilliyet",
}
KIMDEN_MAP = {
    "Sahibinden": "sahibinden", "Emlak Ofisinden": "emlak_ofisi",
    "İnşaat Firmasından": "insaat_firmasi", "Bankadan": "banka",
}
FLAG_COLS = ["exclude", "yapi_var", "yapi_fiyata_dahil", "hobi_bahcesi",
             "gabari_serbest", "koordinat_yaklasik"]


def load_raw() -> pd.DataFrame:
    df = pd.read_csv(PRIVATE / "ilanlar_export.tsv", sep="\t", dtype={"ilan_no": "int64"})
    df = df.dropna(subset=["ilan_no", "fiyat_tl", "m2"]).copy()
    latlon = df["koordinat"].str.split(",", expand=True)
    df["latitude"] = pd.to_numeric(latlon[0].str.strip())
    df["longitude"] = pd.to_numeric(latlon[1].str.strip())
    for c in ["fiyat_tl", "m2", "emsal", "gabari", "ada", "parsel"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df["ilan_tarihi"] = pd.to_datetime(df["ilan_tarihi"]).dt.date
    df["toplama_tarihi"] = pd.to_datetime(df["toplama_tarihi"]).dt.date
    return df


def stable_ids(df: pd.DataFrame) -> pd.DataFrame:
    """Identifiant public P001… stable : on réutilise la table de correspondance existante."""
    path = PRIVATE / "id_map.csv"
    mapping = pd.read_csv(path) if path.exists() else pd.DataFrame(columns=["ilan_no", "point_id"])
    known = dict(zip(mapping["ilan_no"].astype("int64"), mapping["point_id"]))
    nxt = 1 + max([int(p[1:]) for p in known.values()], default=0)
    for ilan in df["ilan_no"]:
        if ilan not in known:
            known[ilan] = f"P{nxt:03d}"
            nxt += 1
    pd.DataFrame({"ilan_no": list(known), "point_id": list(known.values())}).to_csv(path, index=False)
    df["point_id"] = df["ilan_no"].map(known)
    return df


def main():
    df = load_raw()

    # Décisions du contrôle manuel (annonces vérifiées une à une)
    review = pd.read_csv(PRIVATE / "manual_review.csv", dtype={"ilan_no": "int64"})
    df = df.merge(review, on="ilan_no", how="left")
    for c in FLAG_COLS:
        df[c] = df[c].fillna(0).astype(int)
    df["exclude_reason"] = df["exclude_reason"].fillna("")

    # Classes harmonisées
    df["imar_class"] = df["imar_durumu"].map(IMAR_MAP).fillna("diger")
    df["tapu_class"] = df["tapu_durumu"].map(TAPU_MAP).fillna("belirtilmemis")
    df["kimden_class"] = df["kimden"].map(KIMDEN_MAP).fillna("diger")

    # Emsal manquant : on reprend celui d'une autre annonce de la même parcelle (même plan d'urbanisme)
    parcel_emsal = df.dropna(subset=["emsal"]).groupby(["ada", "parsel"])["emsal"].first()
    miss = df["emsal"].isna()
    df.loc[miss, "emsal"] = [parcel_emsal.get((a, p), np.nan) for a, p in df.loc[miss, ["ada", "parsel"]].values]
    df["emsal_missing"] = df["emsal"].isna().astype(int)
    df["gabari_missing"] = (df["gabari"].isna() & (df["gabari_serbest"] == 0)).astype(int)

    # Cible
    df["unit_tl_m2"] = df["fiyat_tl"] / df["m2"]
    df["log_unit_tl_m2"] = np.log(df["unit_tl_m2"])

    df = stable_ids(df).sort_values("point_id").reset_index(drop=True)

    # Géométrie + coordonnées projetées
    gdf = gpd.GeoDataFrame(df, geometry=gpd.points_from_xy(df["longitude"], df["latitude"]), crs=CRS_WGS84)
    utm = gdf.to_crs(CRS_UTM)
    gdf["x"] = utm.geometry.x.round(2)
    gdf["y"] = utm.geometry.y.round(2)

    # 1) Version privée complète (annexe du rapport, jamais sur GitHub)
    gdf.drop(columns="geometry").to_csv(PRIVATE / "value_points_private.csv", index=False)

    # 2) Version publique : uniquement les variables du modèle
    public_cols = ["point_id", "ilan_tarihi", "mahalle", "imar_class", "m2", "fiyat_tl", "unit_tl_m2",
                   "emsal", "gabari", "gabari_serbest", "tapu_class", "kimden_class",
                   "hobi_bahcesi", "yapi_var", "yapi_fiyata_dahil", "koordinat_yaklasik",
                   "exclude", "exclude_reason", "latitude", "longitude", "x", "y"]
    pub = gdf[public_cols + ["geometry"]].copy()
    pub.drop(columns="geometry").to_csv(PROCESSED / "value_points.csv", index=False)
    pub.to_file(PROCESSED / "value_points.geojson", driver="GeoJSON")
    pub.to_file(PROCESSED / "value_points.gpkg", layer="value_points", driver="GPKG")
    shp = pub.rename(columns={"ilan_tarihi": "ilan_tar", "imar_class": "imar", "unit_tl_m2": "tl_m2",
                              "gabari_serbest": "gab_serb", "tapu_class": "tapu", "kimden_class": "kimden",
                              "hobi_bahcesi": "hobi", "yapi_fiyata_dahil": "yapi_fiy",
                              "koordinat_yaklasik": "koord_yak", "exclude_reason": "excl_why"})
    shp["ilan_tar"] = shp["ilan_tar"].astype(str)
    (PROCESSED / "shp").mkdir(exist_ok=True)
    shp.to_file(PROCESSED / "shp" / "value_points.shp", driver="ESRI Shapefile", encoding="utf-8")

    # Résumé
    keep = gdf[gdf["exclude"] == 0]
    print(f"Annonces : {len(gdf)}  |  utilisables : {len(keep)}  |  exclues : {int(gdf['exclude'].sum())}")
    print(f"Période des annonces : {gdf['ilan_tarihi'].min()} -> {gdf['ilan_tarihi'].max()}")
    print("\nTL/m² (utilisables) :")
    print(keep["unit_tl_m2"].describe().round(0).to_string())
    print("\nPar zonage :")
    print(keep.groupby("imar_class")["unit_tl_m2"].agg(["count", "median"]).round(0).to_string())
    print("\nPar type de titre :")
    print(keep.groupby("tapu_class")["unit_tl_m2"].agg(["count", "median"]).round(0).to_string())
    print("\nEmsal manquant :", int(keep["emsal_missing"].sum()), "/", len(keep))


if __name__ == "__main__":
    main()
