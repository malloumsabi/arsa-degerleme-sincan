"""Chemins et constantes du projet (BSM419 — Arsa Değerleme Sistemi, Sincan)."""
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

DATA = ROOT / "data"
PRIVATE = DATA / "private"        # jamais publié (URL, İlan No, Ada/Parsel) -> .gitignore
PROCESSED = DATA / "processed"    # données publiques du modèle
LAYERS = Path(os.environ.get("ARSA_LAYERS", DATA / "layers"))   # couches GEE + OSM stockées dans le backend
MODELS = Path(os.environ.get("ARSA_MODELS", ROOT / "models"))
OUTPUTS = ROOT / "outputs"

CRS_WGS84 = "EPSG:4326"
CRS_UTM = "EPSG:32636"            # UTM zone 36N (Ankara), en mètres

PROJECT_TITLE = "Karar Destek için CBS ve Makine Öğrenmesi Tabanlı Arsa Değerleme Sistemi"
STUDY_AREA = "Sincan, Ankara"
ADVISOR = "Dr. Öğr. Üyesi Sohaib K. M. Abujayyab"
AUTHORS = ["Malloum Soultan Sabi (2110205677)"]
COURSE = "CME434 Coğrafi Bilgi Sistemleri, Karabük Üniversitesi"   # libellé exigé pour le README (le PDF dit aussi BSM419)
APP_GRID_STEP = 90                # pas de la grille dans l'application (m) ; carte officielle à 30 m dans outputs/

for p in (PRIVATE, PROCESSED, LAYERS, MODELS, OUTPUTS):
    p.mkdir(parents=True, exist_ok=True)
