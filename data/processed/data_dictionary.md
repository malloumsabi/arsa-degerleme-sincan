# Dictionnaire des données — regression_dataset.csv

Projet : Karar Destek için CBS ve Makine Öğrenmesi Tabanlı Arsa Değerleme Sistemi (Sincan, Ankara)

Système de coordonnées de travail : EPSG:32636 (WGS 84 / UTM 36N). Données manquantes : cellule vide.

| Variable | Description | Source | Date | Résolution / méthode | Unité |
|---|---|---|---|---|---|
| ilan_no | Identifiant public anonyme du point (P001…). Correspondance avec le vrai İlan No dans l'annexe privée | — | — | — | — |
| lat, lon | Coordonnées de la parcelle (centre de la parcelle TKGM) | TKGM Parsel Sorgu (parselsorgu.tkgm.gov.tr) | date de collecte | point | degrés WGS84 |
| x, y | Coordonnées projetées | calculé | — | — | m, UTM 36N (EPSG:32636) |
| unit_tl_m2 | Prix demandé / surface = variable cible (modélisée en log) | annonce sahibinden.com | ilan_tarihi | — | TL/m² |
| m2, log_m2 | Surface de la parcelle (ou de la part vendue) et son logarithme | annonce | ilan_tarihi | — | m² |
| emsal | Coefficient d'emprise (KAKS / emsal) ; vide si non indiqué | annonce | ilan_tarihi | — | ratio |
| gabari | Hauteur maximale autorisée ; vide si non indiquée | annonce | ilan_tarihi | — | m |
| gabari_serbest | 1 si la hauteur est « Serbest » (libre) | annonce | ilan_tarihi | — | 0/1 |
| hobi_bahcesi | 1 si l'annonce est un jardin d'agrément (hobi bahçesi) | contrôle manuel | — | — | 0/1 |
| yapi_fiyata_dahil | 1 si une construction est incluse dans le prix | contrôle manuel | — | — | 0/1 |
| imar_* | Zonage (imar durumu) en variables indicatrices : konut, villa, ticari, ticari_konut, sanayi, tarla, bag_bahce | annonce | ilan_tarihi | — | 0/1 |
| tapu_* | Type de titre : mustakil, hisseli, kooperatif_hisseli | annonce | ilan_tarihi | — | 0/1 |
| ndvi_300 | Indice de végétation NDVI = (B8−B4)/(B8+B4) | Sentinel-2 L2A (COPERNICUS/S2_SR_HARMONIZED), médiane 2026-04-01 → 2026-10-31, nuages masqués (SCL) | 2026 | 10 m, moyenne focale, rayon 300 m, rééchantillonné sur grille 30 m (EPSG:32636) | indice |
| ndbi_300 | Indice de bâti NDBI = (B11−B8)/(B11+B8) | Sentinel-2 L2A (COPERNICUS/S2_SR_HARMONIZED), médiane 2026-04-01 → 2026-10-31, nuages masqués (SCL) | 2026 | 20 m, moyenne focale, rayon 300 m, rééchantillonné sur grille 30 m (EPSG:32636) | indice |
| mndwi_300 | Indice d'eau MNDWI = (B3−B11)/(B3+B11) | Sentinel-2 L2A (COPERNICUS/S2_SR_HARMONIZED), médiane 2026-04-01 → 2026-10-31, nuages masqués (SCL) | 2026 | 20 m, moyenne focale, rayon 300 m, rééchantillonné sur grille 30 m (EPSG:32636) | indice |
| viirs_rad | Lumières nocturnes (radiance moyenne, médiane mensuelle) | NOAA VIIRS DNB VCMSLCFG | 2025-01 → 2026-11 | ≈ 463 m, bilinéaire → 30 m | nW/cm²/sr |
| elevation_m | Altitude | SRTM 1 arc-sec (USGS/SRTMGL1_003) | 2000 | 30 m | m |
| slope_deg | Pente | SRTM (ee.Terrain.slope) | 2000 | 30 m | degrés |
| built_frac_300 | Part de surface bâtie (classe 50) | ESA WorldCover v200 (2021), 10 m | 2021 | moyenne focale, rayon 300 m, rééchantillonné sur grille 30 m (EPSG:32636) | fraction 0–1 |
| crop_frac_300 | Part de cultures (classe 40) | ESA WorldCover v200 (2021), 10 m | 2021 | moyenne focale, rayon 300 m, rééchantillonné sur grille 30 m (EPSG:32636) | fraction 0–1 |
| green_frac_300 | Part d'arbres + prairies (classes 10, 30) | ESA WorldCover v200 (2021), 10 m | 2021 | moyenne focale, rayon 300 m, rééchantillonné sur grille 30 m (EPSG:32636) | fraction 0–1 |
| ghsl_built_300 | Fraction de surface bâtie | JRC GHSL P2023A GHS_BUILT_S, 100 m | 2020 | moyenne focale, rayon 300 m, rééchantillonné sur grille 30 m (EPSG:32636) | fraction 0–1 |
| ghsl_change_300 | Évolution de la fraction bâtie 2010 → 2020 (dynamique d'urbanisation) | JRC GHSL P2023A GHS_BUILT_S, 100 m | 2010, 2020 | moyenne focale, rayon 300 m, rééchantillonné sur grille 30 m (EPSG:32636) | Δ fraction |
| dist_main_road_m | Distance à la route principale la plus proche (motorway → secondary) | OpenStreetMap via osmnx (Overpass), date d'extraction : 2026-12-18 | 2026-12-18 | vecteur | m |
| dist_rail_station_m | Distance à la gare / station de métro ou Başkentray la plus proche | OpenStreetMap via osmnx (Overpass), date d'extraction : 2026-12-18 | 2026-12-18 | vecteur | m |
| dist_bus_stop_m | Distance à l'arrêt de bus le plus proche | OpenStreetMap via osmnx (Overpass), date d'extraction : 2026-12-18 | 2026-12-18 | vecteur | m |
| n_bus_stops_500m | Nombre d'arrêts de bus à moins de 500 m | OpenStreetMap via osmnx (Overpass), date d'extraction : 2026-12-18 | 2026-12-18 | vecteur | nombre |
| dist_school_m | Distance à l'école la plus proche (école, lycée, université, maternelle) | OpenStreetMap via osmnx (Overpass), date d'extraction : 2026-12-18 | 2026-12-18 | vecteur | m |
| dist_hospital_m | Distance à l'hôpital / la clinique la plus proche | OpenStreetMap via osmnx (Overpass), date d'extraction : 2026-12-18 | 2026-12-18 | vecteur | m |
| dist_park_m | Distance au parc / jardin / aire de jeux le plus proche | OpenStreetMap via osmnx (Overpass), date d'extraction : 2026-12-18 | 2026-12-18 | vecteur | m |
| dist_water_m | Distance au cours d'eau / plan d'eau le plus proche | OpenStreetMap via osmnx (Overpass), date d'extraction : 2026-12-18 | 2026-12-18 | vecteur | m |
| dist_industrial_m | Distance à la zone industrielle la plus proche (dont OSB) | OpenStreetMap via osmnx (Overpass), date d'extraction : 2026-12-18 | 2026-12-18 | vecteur | m |
| dist_mall_m | Distance au centre commercial le plus proche | OpenStreetMap via osmnx (Overpass), date d'extraction : 2026-12-18 | 2026-12-18 | vecteur | m |
| dist_sincan_center_m | Distance à la mairie de Sincan | géocodage OSM (Nominatim) | 2026-12-18 | vecteur | m |
| dist_kizilay_m | Distance à Kızılay (centre d'Ankara) | géocodage OSM (Nominatim) | 2026-12-18 | vecteur | m |

Les annonces ont été collectées à la main sur sahibinden.com (pas de robot), sans nom ni téléphone de vendeur. Les URL et les numéros d'annonce réels sont dans l'annexe privée du rapport et ne sont pas publiés.
