"""Étape 5 — Modèles RF / XGBoost / LightGBM, réglage des hyperparamètres, validation croisée spatiale par blocs, SHAP.

Cible : log(TL/m²). Les métriques sont rapportées en TL/m² (prédiction = exp(log prédit)).
Évaluation : validation croisée imbriquée (nested) —
    boucle externe : GroupKFold sur des blocs spatiaux (k-means sur x, y) -> performance honnête ;
    boucle interne : RandomizedSearchCV avec GroupKFold sur les blocs du jeu d'entraînement -> réglage.
Le modèle final est réglé puis entraîné sur toutes les données, enregistré avec un numéro de version et une date.

python train.py              -> data/processed/regression_dataset.csv
python train.py --synthetic  -> test du pipeline sur le jeu synthétique
"""
from __future__ import annotations

import argparse
import json
import warnings
from datetime import datetime
from zoneinfo import ZoneInfo

import joblib
import numpy as np
import pandas as pd
from lightgbm import LGBMRegressor
from sklearn.cluster import KMeans
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from sklearn.model_selection import GroupKFold, KFold, RandomizedSearchCV, cross_val_predict
from xgboost import XGBRegressor

from config import DATA, MODELS, OUTPUTS, PROCESSED
from model_io import save_bundle
from features import feature_columns

warnings.filterwarnings("ignore")
SEED = 42
TZ = ZoneInfo("Europe/Istanbul")

SPACES = {
    "RandomForest": (
        lambda: RandomForestRegressor(random_state=SEED, n_jobs=2),
        {"n_estimators": [200, 400], "max_depth": [None, 4, 6, 10], "min_samples_leaf": [1, 2, 3, 5],
         "max_features": [0.3, 0.5, 0.8, 1.0]}),
    "XGBoost": (
        lambda: XGBRegressor(random_state=SEED, n_jobs=2, tree_method="hist", verbosity=0),
        {"n_estimators": [200, 400, 800], "learning_rate": [0.02, 0.05, 0.1], "max_depth": [2, 3, 4, 6],
         "subsample": [0.7, 0.85, 1.0], "colsample_bytree": [0.5, 0.7, 1.0], "min_child_weight": [1, 2, 4],
         "reg_lambda": [0.5, 1.0, 5.0]}),
    "LightGBM": (
        lambda: LGBMRegressor(random_state=SEED, n_jobs=2, verbose=-1, subsample_freq=1),
        {"n_estimators": [200, 400, 800], "learning_rate": [0.02, 0.05, 0.1], "num_leaves": [4, 8, 15],
         "min_child_samples": [2, 3, 5, 8], "subsample": [0.7, 0.85, 1.0], "colsample_bytree": [0.5, 0.7, 1.0],
         "reg_lambda": [0.0, 1.0, 5.0]}),
}


# ------------------------------------------------------------------ utilitaires
def spatial_blocks(x, y, n_blocks: int) -> np.ndarray:
    return KMeans(n_clusters=n_blocks, n_init=10, random_state=SEED).fit_predict(np.c_[x, y])


def usable_features(ds: pd.DataFrame, max_missing: float = 0.8) -> list[str]:
    cols = []
    for c in feature_columns():
        s = ds[c]
        if s.isna().mean() > max_missing or s.nunique(dropna=True) <= 1:
            continue
        cols.append(c)
    return cols


def metrics(y_tl: np.ndarray, pred_log: np.ndarray) -> dict:
    pred_tl = np.exp(pred_log)
    return {"R2": r2_score(y_tl, pred_tl), "RMSE_TL_m2": float(np.sqrt(mean_squared_error(y_tl, pred_tl))),
            "MAE_TL_m2": mean_absolute_error(y_tl, pred_tl),
            "MAPE_%": float(np.mean(np.abs(pred_tl - y_tl) / y_tl) * 100),
            "R2_log": r2_score(np.log(y_tl), pred_log)}


def tune(name: str, X, y, groups, n_iter: int, n_splits: int):
    make, space = SPACES[name]
    k = max(2, min(n_splits, len(np.unique(groups))))
    search = RandomizedSearchCV(make(), space, n_iter=n_iter, cv=GroupKFold(n_splits=k),
                                scoring="neg_root_mean_squared_error", random_state=SEED, n_jobs=1, refit=True)
    search.fit(X, y, groups=groups)
    return search


# ------------------------------------------------------------------ entraînement complet
def run_training(ds: pd.DataFrame, n_iter: int = 25, outer_splits: int = 5, models: list[str] | None = None,
                 n_blocks: int | None = None, log=print) -> dict:
    models = models or list(SPACES)
    feats = usable_features(ds)
    X, y_tl = ds[feats], ds["unit_tl_m2"].values.astype(float)
    y = np.log(y_tl)
    n_blocks = n_blocks or int(np.clip(len(ds) // 5, 5, 12))
    blocks = spatial_blocks(ds["x"].values, ds["y"].values, n_blocks)
    outer = GroupKFold(n_splits=min(outer_splits, n_blocks))
    log(f"{len(ds)} points, {len(feats)} variables utilisées, {n_blocks} blocs spatiaux, {outer.n_splits} plis")

    oof = pd.DataFrame({"ilan_no": ds["ilan_no"].values, "observed_tl_m2": y_tl, "block": blocks})
    rows = []
    # Référence naïve : médiane des blocs d'entraînement
    base = np.empty(len(y))
    for tr, te in outer.split(X, y, blocks):
        base[te] = np.median(y[tr])
    rows.append({"model": "Referans (medyan)", "cv": "mekânsal blok", **metrics(y_tl, base)})
    oof["pred_Reference"] = np.exp(base)

    finals, params = {}, {}
    for name in models:
        pred = np.empty(len(y))
        for tr, te in outer.split(X, y, blocks):
            s = tune(name, X.iloc[tr], y[tr], blocks[tr], n_iter, 4)
            pred[te] = s.best_estimator_.predict(X.iloc[te])
        m_sp = metrics(y_tl, pred)
        oof[f"pred_{name}"] = np.exp(pred)
        final = tune(name, X, y, blocks, n_iter, 5)       # réglage final sur toutes les données
        finals[name], params[name] = final.best_estimator_, final.best_params_
        rnd = cross_val_predict(SPACES[name][0]().set_params(**final.best_params_), X, y,
                                cv=KFold(5, shuffle=True, random_state=SEED))
        m_rnd = metrics(y_tl, rnd)
        rows.append({"model": name, "cv": "mekânsal blok", **m_sp})
        rows.append({"model": name, "cv": "rastgele (iyimser)", **m_rnd})
        log(f"{name:12s} spatiale R²={m_sp['R2']:.3f} RMSE={m_sp['RMSE_TL_m2']:.0f} | aléatoire R²={m_rnd['R2']:.3f}")

    table = pd.DataFrame(rows)
    spatial = table[(table.cv == "mekânsal blok") & (table.model.isin(models))]
    best = spatial.sort_values("RMSE_TL_m2").iloc[0]["model"]
    resid = np.log(oof["observed_tl_m2"]) - np.log(oof[f"pred_{best}"])
    return {"table": table, "oof": oof, "finals": finals, "params": params, "best": best, "features": feats,
            "n_blocks": n_blocks, "X": X, "resid_q": {q: float(np.quantile(resid, q)) for q in (0.1, 0.5, 0.9)}}


def save_version(res: dict, ds: pd.DataFrame, note: str = "", models_dir=MODELS) -> dict:
    reg_path = models_dir / "registry.json"
    registry = json.loads(reg_path.read_text()) if reg_path.exists() else {"versions": [], "current": None}
    version = f"v{len(registry['versions']) + 1}"
    now = datetime.now(TZ).strftime("%Y-%m-%d %H:%M")
    bundle = {"version": version, "trained_at": now, "model_name": res["best"], "model": res["finals"][res["best"]],
              "all_models": res["finals"], "features": res["features"], "target": "log(unit_tl_m2)",
              "resid_q": res["resid_q"], "n_train": len(ds), "params": res["params"]}
    path = models_dir / f"model_{version}.joblib"
    save_bundle(bundle, path)
    best_row = res["table"].query("model == @res['best'] and cv == 'mekânsal blok'").iloc[0]
    entry = {"version": version, "trained_at": now, "n_train": len(ds), "best_model": res["best"],
             "file": path.name, "note": note,
             "spatial_cv": {k: round(float(best_row[k]), 4) for k in ["R2", "RMSE_TL_m2", "MAE_TL_m2", "MAPE_%", "R2_log"]}}
    registry["versions"].append(entry)
    registry["current"] = version
    reg_path.write_text(json.dumps(registry, indent=2, ensure_ascii=False))
    return entry


# ------------------------------------------------------------------ figures SHAP
def shap_figures(res: dict, figs_dir, out_dir=OUTPUTS):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import shap

    X = res["X"]
    imp = {}
    for name, model in res["finals"].items():
        sv = shap.TreeExplainer(model).shap_values(X)
        imp[name] = pd.Series(np.abs(sv).mean(axis=0), index=X.columns)
        if name == res["best"]:
            plt.figure()
            shap.summary_plot(sv, X, show=False, max_display=15)
            plt.title(f"SHAP — {name} (log TL/m² üzerindeki etki)")
            plt.tight_layout(); plt.savefig(figs_dir / "shap_summary.png", dpi=150, bbox_inches="tight"); plt.close()
    imp = pd.DataFrame(imp).sort_values(res["best"], ascending=False)
    imp.round(4).to_csv(out_dir / "shap_importance.csv")
    top = imp.head(15)[::-1]
    ax = top.plot.barh(figsize=(8, 6), width=0.8)
    ax.set_xlabel("ortalama |SHAP| (log TL/m²)"); ax.set_title("Değişken önemi (SHAP) — 3 model")
    plt.tight_layout(); plt.savefig(figs_dir / "shap_importance_models.png", dpi=150); plt.close()
    return imp


def obs_vs_pred(res: dict, figs_dir):
    import matplotlib.pyplot as plt
    oof = res["oof"]
    fig, axes = plt.subplots(1, 3, figsize=(13, 4.3), sharex=True, sharey=True)
    lim = [oof["observed_tl_m2"].min() * 0.8, oof["observed_tl_m2"].max() * 1.2]
    for ax, name in zip(axes, [m for m in SPACES if f"pred_{m}" in oof]):
        ax.scatter(oof["observed_tl_m2"], oof[f"pred_{name}"], s=22)
        ax.plot(lim, lim, color="grey", lw=0.8)
        ax.set_xscale("log"); ax.set_yscale("log"); ax.set_xlim(lim); ax.set_ylim(lim)
        r = res["table"].query("model == @name and cv == 'mekânsal blok'").iloc[0]
        ax.set_title(f"{name}\nR² = {r['R2']:.2f}, RMSE = {r['RMSE_TL_m2']:,.0f} TL/m²")
        ax.set_xlabel("gözlenen (TL/m²)")
    axes[0].set_ylabel("blok dışı tahmin (TL/m²)")
    fig.suptitle("Mekânsal blok çapraz doğrulama — örneklem dışı tahminler")
    fig.tight_layout(); fig.savefig(figs_dir / "obs_vs_pred.png", dpi=150); plt.close(fig)


def main(synthetic: bool, n_iter: int, note: str = ""):
    suffix = "_SYNTHETIC" if synthetic else ""
    ds = pd.read_csv((DATA / "layers_synthetic" if synthetic else PROCESSED) / f"regression_dataset{suffix}.csv")
    out = OUTPUTS / ("synthetic_test" if synthetic else "")
    mdir = MODELS / ("synthetic_test" if synthetic else "")
    figs = out / "figures"
    for d in (out, mdir, figs):
        d.mkdir(parents=True, exist_ok=True)

    res = run_training(ds, n_iter=n_iter)
    table = res["table"].round({"R2": 3, "R2_log": 3, "RMSE_TL_m2": 0, "MAE_TL_m2": 0, "MAPE_%": 1})
    table.to_csv(out / "model_comparison.csv", index=False)
    (out / "model_comparison.md").write_text(table.to_markdown(index=False))
    res["oof"].round(1).to_csv(out / "oof_predictions.csv", index=False)
    pd.DataFrame(res["params"]).T.to_csv(out / "best_params.csv")
    entry = save_version(res, ds, note=(note or "ilk eğitim") + (" (SENTETİK)" if synthetic else ""), models_dir=mdir)
    obs_vs_pred(res, figs)
    shap_figures(res, figs, out)
    print(table.to_string(index=False))
    print("Meilleur modèle :", res["best"], "| version", entry["version"], entry["trained_at"])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--synthetic", action="store_true")
    ap.add_argument("--n-iter", type=int, default=25)
    ap.add_argument("--note", default="")
    a = ap.parse_args()
    main(a.synthetic, a.n_iter, a.note)
