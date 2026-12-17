"""Sauvegarde portable des modèles (Linux <-> Windows, versions différentes).

XGBoost est stocké dans son format JSON natif plutôt qu'en pickle binaire, qui peut échouer d'un système
à l'autre (« input stream corrupted »). LightGBM et scikit-learn se sérialisent sans problème.
"""
import joblib


def pack(model):
    from xgboost import XGBRegressor
    if isinstance(model, XGBRegressor):
        return {"kind": "xgboost_json", "json": bytes(model.get_booster().save_raw(raw_format="json"))}
    return {"kind": "pickle", "obj": model}


def unpack(packed):
    if isinstance(packed, dict) and packed.get("kind") == "xgboost_json":
        from xgboost import XGBRegressor
        m = XGBRegressor()
        m.load_model(bytearray(packed["json"]))
        return m
    if isinstance(packed, dict) and packed.get("kind") == "pickle":
        return packed["obj"]
    return packed


def save_bundle(bundle: dict, path):
    out = dict(bundle)
    out["model"] = pack(bundle["model"])
    out.pop("all_models", None)           # inutile pour l'application ; seul le meilleur modèle est servi
    joblib.dump(out, path, compress=3)


def load_bundle_file(path) -> dict:
    bundle = joblib.load(path)
    bundle["model"] = unpack(bundle["model"])
    return bundle
