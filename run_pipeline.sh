#!/usr/bin/env bash
# Reproduit toute la chaîne, des annonces aux cartes. Nécessite data/private/ (annonces) et data/layers/ (GEE + OSM).
set -euo pipefail
cd "$(dirname "$0")/src"
python clean_listings.py     # 1. value_points (CSV, GeoJSON, GPKG, SHP)
python spatial_stats.py      # 2. Global Moran's I + LISA
python build_dataset.py      # 3. regression_dataset.csv + data_dictionary.md
python train.py              # 4. RF / XGBoost / LightGBM, CV spatiale, SHAP, models/registry.json
python predict.py --step 30  # 5. carte 30 m + indice de prix (médiane = 100)
