"""Arsa Değerleme Karar Destek Sistemi — Sincan (Ankara). Streamlit uygulaması.

Tüm katmanlar yerel olarak saklanır (data/layers, data/processed, models). Çalışma sırasında GEE veya Google API'si
kullanılmaz; altlık harita (OpenStreetMap) isteğe bağlıdır.
Çalıştırma:  streamlit run app.py
"""
import io
import json
import os
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import streamlit as st

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

import folium  # noqa: E402
import geopandas as gpd  # noqa: E402
import matplotlib  # noqa: E402
from branca.colormap import LinearColormap  # noqa: E402
from matplotlib.colors import Normalize, TwoSlopeNorm, LogNorm, to_hex  # noqa: E402
from streamlit_folium import st_folium  # noqa: E402

from config import (ADVISOR, APP_GRID_STEP, AUTHORS, COURSE, CRS_UTM, LAYERS, MODELS, OUTPUTS,  # noqa: E402
                    PROCESSED, PROJECT_TITLE, STUDY_AREA)
from features import (FeatureBuilder, IMAR_LEVELS, TAPU_LEVELS, CENTRES, OSM_DIST, listing_features,  # noqa: E402
                      reference_frame, feature_columns)
from predict import (FAIR_TOL, fair_price, interval, load_boundary, make_grid, predict_tl_m2,  # noqa: E402
                     price_index, to_raster, write_tif)
from app_core import (IMAR_LABELS_TR, TAPU_LABELS_TR, TO_UTM, TO_WGS, VAR_TR, overlay_rgba, read_upload,  # noqa: E402
                      registry_table, rgb_overlay, scenario_summary, validate_upload)
from shapely.geometry import Point  # noqa: E402

DATASET = Path(os.environ.get("ARSA_DATASET", PROCESSED / "regression_dataset.csv"))
DISCLAIMER = ("**Sorumluluk reddi:** Bu uygulama bir ders projesidir. Tahminler, elle toplanmış sınırlı sayıda "
              "ilanın *talep edilen* fiyatlarına (gerçekleşen satış değil) ve açık verilere dayanır. Sonuçlar resmî "
              "bir gayrimenkul değerleme raporunun (SPK lisanslı değerleme) yerine geçmez ve yatırım tavsiyesi değildir.")

st.set_page_config(page_title="Arsa Değerleme — Sincan", page_icon="🗺️", layout="wide")


# ====================================================================== önbellek (cache)
@st.cache_resource(show_spinner="Katmanlar yükleniyor…")
def get_fb():
    return FeatureBuilder.load(LAYERS / "sincan_features_30m.tif", LAYERS / "sincan_osm.gpkg")


@st.cache_resource
def get_boundary():
    return load_boundary(LAYERS)


@st.cache_resource(show_spinner="Izgara hazırlanıyor…")
def get_grid():
    grid = make_grid(get_boundary(), APP_GRID_STEP)
    loc = get_fb().location_features(grid["x"], grid["y"])
    lon, lat = TO_WGS.transform(grid["x"], grid["y"])
    grid["lat"], grid["lon"] = lat, lon
    return grid, loc


def registry():
    return json.loads((MODELS / "registry.json").read_text())


@st.cache_resource
def get_bundle(version: str):
    from model_io import load_bundle_file
    entry = next(v for v in registry()["versions"] if v["version"] == version)
    return load_bundle_file(MODELS / entry["file"])


@st.cache_data
def get_points():
    vp = gpd.read_file(PROCESSED / "value_points.gpkg", layer="value_points")
    return vp[vp["exclude"] == 0].reset_index(drop=True)


@st.cache_data
def get_dataset():
    return pd.read_csv(DATASET)


def ref_dict(m2, imar, tapu, emsal=np.nan):
    return {"m2": float(m2), "imar_class": imar, "tapu_class": tapu, "emsal": emsal}


@st.cache_data(show_spinner="Tahmin haritası hesaplanıyor…")
def grid_prediction(version: str, ref_json: str, additions_json: str = "{}") -> np.ndarray:
    """Referans parselin ızgara tahmini (TL/m²). Senaryo eklemeleri: {katman: [[x, y], ...]}."""
    grid, loc = get_grid()
    ref = json.loads(ref_json)
    loc = loc.copy()
    for layer, pts in json.loads(additions_json).items():
        col = OSM_DIST[layer]
        for x, y in pts:
            loc[col] = np.minimum(loc[col].values, np.hypot(grid["x"] - x, grid["y"] - y)).astype("float32")
    lst = listing_features(reference_frame(grid["x"], grid["y"], **ref)).reset_index(drop=True)
    X = pd.concat([lst, loc.reset_index(drop=True)], axis=1)[feature_columns()]
    bundle = get_bundle(version)
    pred = predict_tl_m2(bundle, X)
    rs_cols = [c for c in bundle["features"] if c in get_fb().raster.names]
    pred[X[rs_cols].isna().all(axis=1).values] = np.nan
    return pred


# ====================================================================== yardımcılar (harita)
@st.cache_resource(show_spinner=False)
def get_s2_rgb():
    path = LAYERS / "sincan_s2_rgb_20m.tif"
    return rgb_overlay(path) if path.exists() else None


def layers_meta():
    p = LAYERS / "layers_meta.json"
    return json.loads(p.read_text()) if p.exists() else {}


BASEMAPS = ["OpenStreetMap (internet gerekir)", "Sentinel-2 RGB (yerel, internetsiz)", "Altlık yok"]


def base_map(basemap: str, zoom=10):
    b = get_boundary().to_crs(4326)
    c = b.geometry.union_all().centroid
    m = folium.Map(location=[c.y, c.x], zoom_start=zoom, tiles="OpenStreetMap" if basemap == BASEMAPS[0] else None,
                   control_scale=True)
    if basemap == BASEMAPS[1] and get_s2_rgb() is not None:
        rgba, bounds = get_s2_rgb()
        folium.raster_layers.ImageOverlay(rgba, bounds=bounds, name="Sentinel-2 RGB "
                                          f"({layers_meta().get('s2_rgb_date', '')})", opacity=1).add_to(m)
    folium.GeoJson(b.__geo_interface__, name="Sincan sınırı",
                   style_function=lambda _: {"color": "#222", "weight": 2, "fillOpacity": 0}).add_to(m)
    return m


def add_overlay(m, arr, grid, cmap_name, norm, caption, vmin, vmax):
    cmap = matplotlib.colormaps[cmap_name]
    rgba, bounds = overlay_rgba(arr, grid, cmap, norm)
    folium.raster_layers.ImageOverlay(rgba, bounds=bounds, name=caption, opacity=0.8).add_to(m)
    vals = np.linspace(vmin, vmax, 9)
    LinearColormap([to_hex(cmap(norm(v))) for v in vals], index=list(vals), vmin=vmin, vmax=vmax,
                   caption=caption).add_to(m)


def add_points(m, vp, color="#111"):
    fg = folium.FeatureGroup(name="İlanlar (değer noktaları)")
    for _, r in vp.iterrows():
        folium.CircleMarker([r.latitude, r.longitude], radius=4, color=color, weight=1, fill=True,
                            fill_color="white", fill_opacity=0.9,
                            tooltip=f"{r.point_id} · {IMAR_LABELS_TR.get(r.imar_class, r.imar_class)} · "
                                    f"{r.m2:,.0f} m² · {r.unit_tl_m2:,.0f} TL/m²").add_to(fg)
    fg.add_to(m)


def show_map(m, key, height=540):
    folium.LayerControl(collapsed=True).add_to(m)
    return st_folium(m, height=height, use_container_width=True, returned_objects=["last_clicked"], key=key)


def tl(v):
    return f"{v:,.0f}".replace(",", ".")


def ref_controls(prefix, m2_default=500.0):
    c1, c2, c3 = st.columns(3)
    m2 = c1.number_input("Parsel alanı (m²)", 50.0, 100000.0, m2_default, 50.0, key=f"{prefix}_m2")
    imar = c2.selectbox("İmar durumu", IMAR_LEVELS, format_func=IMAR_LABELS_TR.get, key=f"{prefix}_imar")
    tapu = c3.selectbox("Tapu durumu", TAPU_LEVELS, format_func=TAPU_LABELS_TR.get, key=f"{prefix}_tapu")
    return m2, imar, tapu


def grid_tif_bytes(arr, grid, desc):
    import tempfile
    with tempfile.TemporaryDirectory() as d:
        path = Path(d) / "export.tif"
        write_tif(path, arr, grid, desc)
        return path.read_bytes()


# ====================================================================== başlık ve kenar çubuğu
def header():
    st.title(PROJECT_TITLE)
    st.caption(f"Çalışma alanı: **{STUDY_AREA}** · Hazırlayan: **{', '.join(AUTHORS)}** · "
               f"Danışman: **{ADVISOR}** · {COURSE}")


PAGES = ["📍 Tahmin & adil fiyat", "🔎 Bütçeye göre arama", "🧪 Senaryo analizi", "🗺️ Fiyat endeksi haritası",
         "📤 Veri yükle & yeniden eğit", "ℹ️ Yöntem & veri"]

header()
with st.sidebar:
    st.markdown("### Menü")
    page = st.radio("Sayfa", PAGES, label_visibility="collapsed")
    basemap = st.radio("Altlık harita", BASEMAPS, index=0)
    if basemap == BASEMAPS[1]:
        st.caption(f"Sentinel-2 L2A, {layers_meta().get('s2_rgb_date', '?')} (GEE'den bir kez dışa aktarıldı)")
    reg = registry()
    versions = [v["version"] for v in reg["versions"]]
    version = st.selectbox("Model versiyonu", versions, index=versions.index(reg["current"]))
    info = next(v for v in reg["versions"] if v["version"] == version)
    st.caption(f"**{info['best_model']}** · {info['trained_at']} · n = {info['n_train']}  \n"
               f"Mekânsal CV: R² = {info['spatial_cv']['R2']:.2f}, RMSE = {tl(info['spatial_cv']['RMSE_TL_m2'])} TL/m²")
    st.divider()
    st.caption(DISCLAIMER)

bundle = get_bundle(version)
fb = get_fb()


# ====================================================================== 1. tahmin & adil fiyat
def page_predict():
    st.subheader("Tıklanan nokta veya ilan için değer tahmini ve adil fiyat kontrolü")
    left, right = st.columns([3, 2])
    with left:
        m = base_map(basemap)
        add_points(m, get_points())
        pick = st.session_state.get("pick")
        if pick:
            folium.Marker(pick, icon=folium.Icon(color="red", icon="map-marker")).add_to(m)
        out = show_map(m, "map_predict")
        if out and out.get("last_clicked"):
            new = (round(out["last_clicked"]["lat"], 6), round(out["last_clicked"]["lng"], 6))
            if new != pick:
                st.session_state["pick"] = new
                st.rerun()
        st.caption("Haritaya tıklayın veya sağdaki koordinat kutusunu kullanın.")
    with right:
        pick = st.session_state.get("pick")
        txt = st.text_input("Koordinat (enlem, boylam)", value=f"{pick[0]}, {pick[1]}" if pick else "",
                            placeholder="39.9713, 32.5805")
        m2, imar, tapu = ref_controls("p")
        c1, c2 = st.columns(2)
        emsal = c1.number_input("Emsal (0 = bilinmiyor)", 0.0, 5.0, 0.0, 0.05)
        hobi = c2.checkbox("Hobi bahçesi")
        asking = st.number_input("İlan fiyatı — toplam TL (isteğe bağlı, adil fiyat kontrolü için)", 0.0,
                                 1e10, 0.0, 10000.0, format="%.0f")
    if not txt.strip():
        st.info("Haritaya tıklayarak veya koordinat girerek bir nokta seçin.")
        return
    try:
        lat, lon = [float(v) for v in txt.replace(";", ",").split(",")[:2]]
    except ValueError:
        st.error("Koordinat biçimi: enlem, boylam (ör. 39.9713, 32.5805)")
        return
    x, y = TO_UTM.transform(lon, lat)
    if not get_boundary().geometry.union_all().buffer(500).contains(Point(x, y)):
        st.warning("Nokta Sincan sınırı dışında: tahmin güvenilir değildir.")
    df = pd.DataFrame([{**ref_dict(m2, imar, tapu, emsal if emsal > 0 else np.nan),
                        "hobi_bahcesi": int(hobi), "x": x, "y": y}])
    X = fb.build(df)
    pred = float(predict_tl_m2(bundle, X)[0])
    lo, hi = interval(bundle, np.array([pred]))
    st.markdown(f"#### Sonuç — {lat:.5f}, {lon:.5f}")
    a, b, c, d = st.columns(4)
    a.metric("Tahmini birim değer", f"{tl(pred)} TL/m²")
    b.metric("Tahmini toplam değer", f"{tl(pred * m2)} TL")
    c.metric("%80 aralık — alt", f"{tl(lo[0])} TL/m²")
    d.metric("%80 aralık — üst", f"{tl(hi[0])} TL/m²")
    verdict = None
    res_col, shap_col = st.columns([2, 3])
    with res_col:
        if asking > 0:
            label, gap = fair_price(asking / m2, pred)
            verdict = label
            color = {"ucuz": "green", "makul": "blue", "pahalı": "red"}[label]
            st.markdown(f"### Adil fiyat: :{color}[**{label.upper()}**]")
            st.write(f"İlan birim fiyatı **{tl(asking / m2)} TL/m²**; tahminden **{gap:+.1%}** farklı. "
                     f"Kural: fark < −{FAIR_TOL:.0%} → ucuz, ±{FAIR_TOL:.0%} içinde → makul, > +{FAIR_TOL:.0%} → pahalı.")
        else:
            st.caption("Adil fiyat kontrolü için ilanın toplam fiyatını girin.")
        st.caption(f"Model: {bundle['model_name']} {bundle['version']} ({bundle['trained_at']}). Aralık, mekânsal "
                   "çapraz doğrulamadaki hataların %10–%90 dilimlerinden hesaplanır.")
    with shap_col:
        import altair as alt
        import shap
        sv = shap.TreeExplainer(bundle["model"]).shap_values(X[bundle["features"]])[0]
        contrib = pd.Series(sv, index=bundle["features"])
        top = contrib.reindex(contrib.abs().sort_values(ascending=False).index[:8])
        cdf = pd.DataFrame({"değişken": [VAR_TR.get(k, k) for k in top.index], "etki": top.values,
                            "yön": np.where(top.values > 0, "değeri artırıyor", "değeri azaltıyor")})
        st.markdown("**Bu tahmini en çok etkileyen değişkenler** (SHAP, log TL/m²)")
        st.altair_chart(alt.Chart(cdf).mark_bar().encode(
            x=alt.X("etki:Q", title="SHAP etkisi"), y=alt.Y("değişken:N", sort=None, title=None, axis=alt.Axis(labelLimit=240, labelOverlap=False)),
            color=alt.Color("yön:N", scale=alt.Scale(domain=["değeri artırıyor", "değeri azaltıyor"],
                                                       range=["#c0392b", "#2471a3"]), legend=alt.Legend(title=None,
                                                                                                         orient="bottom"))
        ).properties(height=300), width="stretch")
    row = {"enlem": lat, "boylam": lon, "m2": m2, "imar": imar, "tapu": tapu,
           "tahmin_tl_m2": round(pred), "tahmin_toplam_tl": round(pred * m2), "aralik_alt": round(lo[0]),
           "aralik_ust": round(hi[0]), "ilan_fiyati_tl": asking or None, "degerlendirme": verdict,
           "model": f"{bundle['model_name']} {bundle['version']}"}
    st.download_button("Sonucu indir (CSV)", pd.DataFrame([row]).to_csv(index=False).encode("utf-8-sig"),
                       "tahmin.csv", "text/csv")


# ====================================================================== 2. bütçeye göre arama
def page_search():
    st.subheader("Bütçe, alan ve imar durumuna göre uygun bölgeler ve ilanlar")
    c1, c2 = st.columns([1, 3])
    with c1:
        budget = st.number_input("Bütçe (TL)", 100000.0, 1e10, 3_000_000.0, 100000.0, format="%.0f")
        m2 = st.number_input("İstenen alan (m²)", 50.0, 100000.0, 500.0, 50.0)
        imar = st.selectbox("İmar durumu", IMAR_LEVELS, format_func=IMAR_LABELS_TR.get)
        tapu = st.selectbox("Tapu", TAPU_LEVELS, format_func=TAPU_LABELS_TR.get)
        st.markdown("**Filtreler**")
        rail = st.slider("Raylı sistem istasyonuna en fazla (km)", 0.5, 30.0, 30.0, 0.5)
        road = st.slider("Ana yola en fazla (km)", 0.1, 10.0, 10.0, 0.1)
        ind = st.slider("Sanayi alanına en az (km)", 0.0, 5.0, 0.0, 0.1)
        slope = st.slider("En fazla eğim (°)", 1.0, 45.0, 45.0, 1.0)
    grid, loc = get_grid()
    pred = grid_prediction(version, json.dumps(ref_dict(m2, imar, tapu)))
    total = pred * m2
    mask = (total <= budget) & np.isfinite(pred)
    mask &= loc["dist_rail_station_m"].values <= rail * 1000
    mask &= loc["dist_main_road_m"].values <= road * 1000
    mask &= loc["dist_industrial_m"].values >= ind * 1000
    if "slope_deg" in loc:
        mask &= np.nan_to_num(loc["slope_deg"].values, nan=0) <= slope
    with c2:
        a, b, c = st.columns(3)
        a.metric("Uygun hücre", tl(mask.sum()))
        b.metric("Uygun alan", f"{mask.sum() * APP_GRID_STEP ** 2 / 1e6:,.1f} km²")
        c.metric("Uygun bölgelerde medyan", f"{tl(np.nanmedian(pred[mask]))} TL/m²" if mask.any() else "—")
        m = base_map(basemap)
        arr = to_raster(grid, np.where(mask, pred, np.nan))
        if mask.any():
            vmin, vmax = np.nanpercentile(pred[mask], [2, 98])
            vmax = max(vmax, vmin + 1)
            add_overlay(m, arr, grid, "viridis", Normalize(vmin, vmax), "Uygun hücreler — tahmini TL/m²", vmin, vmax)
        vp = get_points()
        ok = vp[(vp.fiyat_tl <= budget) & (vp.imar_class == imar)]
        add_points(m, ok, color="#d62728")
        show_map(m, "map_search", 500)
    st.markdown(f"**Bütçeye uygun mevcut ilanlar** ({IMAR_LABELS_TR[imar]}, ≤ {tl(budget)} TL)")
    lo_m2, hi_m2 = st.slider("İlan alanı aralığı (m²)", 0, int(max(vp.m2.max(), 1000)),
                             (0, int(max(vp.m2.max(), 1000))))
    ok = ok[(ok.m2 >= lo_m2) & (ok.m2 <= hi_m2)]
    st.dataframe(ok[["point_id", "mahalle", "m2", "fiyat_tl", "unit_tl_m2", "tapu_class", "emsal"]]
                 .rename(columns={"point_id": "nokta", "fiyat_tl": "fiyat (TL)", "unit_tl_m2": "TL/m²"}),
                 hide_index=True, width="stretch")
    res = pd.DataFrame({"enlem": grid["lat"][mask].round(6), "boylam": grid["lon"][mask].round(6),
                        "tahmin_tl_m2": pred[mask].round(0), "tahmin_toplam_tl": total[mask].round(0)})
    st.download_button("Uygun hücreleri indir (CSV)", res.to_csv(index=False).encode("utf-8-sig"),
                       "uygun_bolgeler.csv", "text/csv")


# ====================================================================== 3. senaryo
def page_scenario():
    st.subheader("Senaryo analizi: emsal değişikliği, yeni metro istasyonu, yeni park")
    kind = st.radio("Senaryo", ["Emsal değişikliği", "Yeni raylı sistem / metro istasyonu", "Yeni park"],
                    horizontal=True)
    m2, imar, tapu = ref_controls("s")
    grid, _ = get_grid()
    site = None
    if kind == "Emsal değişikliği":
        if "emsal" not in bundle["features"]:
            st.warning("Bu model versiyonu emsal değişkenini kullanmıyor (veride çok eksik).")
        c1, c2 = st.columns(2)
        e0 = c1.number_input("Mevcut emsal", 0.05, 5.0, 0.30, 0.05)
        e1 = c2.number_input("Yeni emsal", 0.05, 5.0, 1.00, 0.05)
        base = grid_prediction(version, json.dumps(ref_dict(m2, imar, tapu, e0)))
        scen = grid_prediction(version, json.dumps(ref_dict(m2, imar, tapu, e1)))
    else:
        layer = "rail_stations" if "metro" in kind else "parks"
        pick = st.session_state.get(f"site_{layer}")
        txt = st.text_input("Yeni tesisin konumu (enlem, boylam) — veya haritaya tıklayın",
                            value=f"{pick[0]}, {pick[1]}" if pick else "")
        if txt.strip():
            try:
                lat, lon = [float(v) for v in txt.split(",")[:2]]
                site = TO_UTM.transform(lon, lat)
            except ValueError:
                st.error("Koordinat biçimi: enlem, boylam")
        base = grid_prediction(version, json.dumps(ref_dict(m2, imar, tapu)))
        scen = (grid_prediction(version, json.dumps(ref_dict(m2, imar, tapu)), json.dumps({layer: [list(site)]}))
                if site else base)
    change = (scen / base - 1) * 100
    m = base_map(basemap)
    lim = max(float(np.nanpercentile(np.abs(change), 99.5)), 0.5)
    add_overlay(m, to_raster(grid, change), grid, "RdBu_r", TwoSlopeNorm(0, -lim, lim),
                "Değer değişimi (%)", -lim, lim)
    if site:
        lon_, lat_ = TO_WGS.transform(*site)
        folium.Marker([lat_, lon_], icon=folium.Icon(color="green", icon="star")).add_to(m)
    out = show_map(m, f"map_scen_{kind}", 500)
    if kind != "Emsal değişikliği" and out and out.get("last_clicked"):
        new = (round(out["last_clicked"]["lat"], 6), round(out["last_clicked"]["lng"], 6))
        if new != st.session_state.get(f"site_{layer}"):
            st.session_state[f"site_{layer}"] = new
            st.rerun()
    st.dataframe(scenario_summary(base, scen, grid, site), hide_index=True)
    if kind != "Emsal değişikliği" and not site:
        st.info("Haritaya tıklayarak yeni tesisin yerini seçin.")
    st.download_button("Değişim haritasını indir (GeoTIFF, %)", grid_tif_bytes(to_raster(grid, change), grid,
                       f"scenario change % — {kind}"), "senaryo_degisim.tif", "image/tiff")


# ====================================================================== 4. endeks haritası
def page_index():
    st.subheader("Fiyat endeksi haritası (Sincan medyanı = 100)")
    m2, imar, tapu = ref_controls("i")
    grid, _ = get_grid()
    pred = grid_prediction(version, json.dumps(ref_dict(m2, imar, tapu)))
    idx, med = price_index(pred)
    a, b, c = st.columns(3)
    a.metric("Medyan (endeks = 100)", f"{tl(med)} TL/m²")
    b.metric("En düşük %10 bölge", f"< {np.nanpercentile(idx, 10):.0f}")
    c.metric("En yüksek %10 bölge", f"> {np.nanpercentile(idx, 90):.0f}")
    m = base_map(basemap)
    lo, hi = float(np.nanpercentile(idx, 2)), float(np.nanpercentile(idx, 98))
    lo, hi = min(lo, 99), max(hi, 101)
    add_overlay(m, to_raster(grid, idx), grid, "RdYlBu_r", TwoSlopeNorm(100, lo, hi), "Fiyat endeksi (medyan = 100)", lo, hi)
    add_points(m, get_points())
    out = show_map(m, "map_index", 560)
    if out and out.get("last_clicked"):
        x, y = TO_UTM.transform(out["last_clicked"]["lng"], out["last_clicked"]["lat"])
        i = int(np.argmin(np.hypot(grid["x"] - x, grid["y"] - y)))
        st.info(f"Seçilen hücre: endeks **{idx[i]:.0f}**, tahmini **{tl(pred[i])} TL/m²**")
    import altair as alt
    bins = np.array([0, 50, 75, 90, 110, 125, 150, 200, 1e9])
    labels = ["<50", "50–75", "75–90", "90–110", "110–125", "125–150", "150–200", ">200"]
    hist = pd.Series(pd.cut(idx[np.isfinite(idx)], bins, labels=labels)).value_counts(sort=False).reindex(labels)
    hdf = pd.DataFrame({"endeks sınıfı": labels, "hücre sayısı": hist.fillna(0).astype(int).values})
    st.altair_chart(alt.Chart(hdf).mark_bar(color="#1f77b4").encode(   # sınıflar küçükten büyüğe sıralı
        x=alt.X("endeks sınıfı:N", sort=labels, title="endeks sınıfı", axis=alt.Axis(labelAngle=0)),
        y=alt.Y("hücre sayısı:Q", title="hücre sayısı"),
        tooltip=["endeks sınıfı", "hücre sayısı"]).properties(height=220), width="stretch")
    c1, c2 = st.columns(2)
    c1.download_button(f"Endeks haritasını indir (GeoTIFF, {APP_GRID_STEP} m)",
                       grid_tif_bytes(to_raster(grid, idx), grid, "price index, median = 100"),
                       "fiyat_endeksi.tif", "image/tiff")
    official = OUTPUTS / "price_index_30m.tif"
    if official.exists():
        c2.download_button("Resmî 30 m endeks haritası (GeoTIFF)", official.read_bytes(), official.name, "image/tiff")


# ====================================================================== 5. yükleme & yeniden eğitim
def page_upload():
    st.subheader("Yeni ilan verisi yükle, doğrula ve modeli yeniden eğit")
    template = pd.DataFrame([{"lat": 39.9713, "lon": 32.5805, "fiyat_tl": 2500000, "m2": 500,
                              "imar_durumu": "Konut", "tapu_durumu": "Müstakil Tapu", "emsal": 0.3,
                              "ilan_tarihi": "2026-12-10"}])
    st.download_button("Şablon CSV indir", template.to_csv(index=False).encode("utf-8-sig"), "sablon.csv", "text/csv")
    st.caption("Zorunlu: lat, lon (veya GeoJSON noktası), fiyat_tl veya unit_tl_m2, m2, imar_durumu. "
               "İsteğe bağlı: tapu_durumu, emsal, gabari, ilan_tarihi. Satıcı adı/telefonu yüklemeyin.")
    up = st.file_uploader("CSV veya GeoJSON", type=["csv", "geojson", "json"])
    ds = st.session_state.get("dataset", get_dataset())
    if up is not None:
        try:
            raw = read_upload(up.name, up.getvalue())
        except Exception as e:  # noqa: BLE001
            st.error(f"Dosya okunamadı: {e}")
            return
        valid, report, errors = validate_upload(raw, get_boundary(), ds)
        if errors:
            for e in errors:
                st.error(e)
            return
        n_ok = int((report["durum"] == "✓ geçerli").sum())
        st.write(f"**Doğrulama:** {len(report)} satır → **{n_ok} geçerli**, {len(report) - n_ok} reddedildi.")
        st.dataframe(report, hide_index=True, width="stretch")
        st.download_button("Doğrulama raporunu indir", report.to_csv(index=False).encode("utf-8-sig"),
                           "dogrulama_raporu.csv", "text/csv")
        if n_ok == 0:
            return
        mode = st.radio("Eğitim modu", ["Hızlı (≈1–2 dk)", "Tam (≈5–10 dk)"], horizontal=True)
        if st.button(f"{n_ok} kaydı ekle ve modeli yeniden eğit", type="primary"):
            from train import run_training, save_version
            Xn = fb.build(valid)
            start = len([i for i in ds["ilan_no"] if str(i).startswith("U")])
            new = pd.concat([pd.DataFrame({"ilan_no": [f"U{start + i + 1:03d}" for i in range(len(valid))],
                                           "lat": valid.lat, "lon": valid.lon, "x": valid.x, "y": valid.y,
                                           "unit_tl_m2": valid.unit_tl_m2.round(2),
                                           "ilan_tarihi": valid.ilan_tarihi, "mahalle": "yükleme"}), Xn], axis=1)
            old_pred = predict_tl_m2(bundle, Xn)
            yv = valid.unit_tl_m2.values
            before_new = {"RMSE_TL_m2": float(np.sqrt(np.mean((old_pred - yv) ** 2))),
                          "MAPE_%": float(np.mean(np.abs(old_pred - yv) / yv) * 100)}
            combined = pd.concat([ds, new], ignore_index=True)
            with st.spinner("Yeniden eğitim: 3 model, mekânsal blok çapraz doğrulama…"):
                res = run_training(combined, n_iter=4 if mode.startswith("Hızlı") else 15, log=lambda *_: None)
                entry = save_version(res, combined, note=f"{n_ok} yüklenen kayıt ile yeniden eğitim")
            st.session_state["dataset"] = combined
            get_bundle.clear()
            old = info["spatial_cv"]
            cmp_ = pd.DataFrame({
                "ölçüt": ["Model", "Versiyon", "Tarih", "Eğitim verisi (n)", "R² (mekânsal CV)", "RMSE TL/m² (mekânsal CV)",
                          "MAPE % (mekânsal CV)", "Yeni kayıtlarda RMSE (eski model)", "Yeni kayıtlarda MAPE % (eski model)"],
                "önce": [info["best_model"], info["version"], info["trained_at"], info["n_train"], round(old["R2"], 3),
                         round(old["RMSE_TL_m2"]), round(old["MAPE_%"], 1), round(before_new["RMSE_TL_m2"]),
                         round(before_new["MAPE_%"], 1)],
                "sonra": [entry["best_model"], entry["version"], entry["trained_at"], entry["n_train"],
                          round(entry["spatial_cv"]["R2"], 3), round(entry["spatial_cv"]["RMSE_TL_m2"]),
                          round(entry["spatial_cv"]["MAPE_%"], 1), "—", "—"]})
            st.success(f"Yeni model kaydedildi: {entry['version']} ({entry['trained_at']}) — güncel versiyon yapıldı.")
            st.dataframe(cmp_.astype(str), hide_index=True, width="stretch")
            st.session_state["last_compare"] = cmp_
            st.download_button("Birleştirilmiş veri setini indir (CSV)", combined.to_csv(index=False).encode("utf-8-sig"),
                               "regression_dataset_guncel.csv", "text/csv")
            st.download_button("Yeni modeli indir (.joblib)", (MODELS / entry["file"]).read_bytes(), entry["file"])
    st.markdown("**Model versiyon geçmişi**")
    st.dataframe(registry_table(MODELS), hide_index=True, width="stretch")
    reg = registry()
    choice = st.selectbox("Güncel versiyonu değiştir", [v["version"] for v in reg["versions"]],
                          index=[v["version"] for v in reg["versions"]].index(reg["current"]))
    if choice != reg["current"] and st.button("Bu versiyonu güncel yap"):
        reg["current"] = choice
        (MODELS / "registry.json").write_text(json.dumps(reg, indent=2, ensure_ascii=False))
        st.rerun()


# ====================================================================== 6. yöntem & veri
def page_about():
    st.subheader("Yöntem, veri kaynakları ve model performansı")
    st.markdown(f"""
- **Hedef değişken:** ilanların birim fiyatı (TL/m²), log dönüşümüyle modellenir; hatalar TL/m² olarak raporlanır.
- **Değer noktaları:** sahibinden.com'daki herkese açık *Satılık Arsa* ilanlarından **elle** toplandı (bot yok);
  konum TKGM Parsel Sorgu ile parsel merkezinden alındı. Satıcı adı/telefonu kaydedilmedi; ilan URL'leri ve numaraları
  yalnızca raporun gizli ekinde tutulur.
- **Değişkenler ({len(feature_columns())}):** ilan özellikleri (m², imar, emsal, tapu…), Sentinel-2 / VIIRS / SRTM /
  ESA WorldCover / GHSL (Google Earth Engine'den **bir kez** dışa aktarıldı, 30 m) ve OpenStreetMap uzaklıkları.
- **Modeller:** Random Forest, XGBoost, LightGBM; hiperparametre ayarı + **mekânsal blok çapraz doğrulama**
  (k-means blokları, GroupKFold, iç içe); yorumlama için SHAP.
- **Harita:** referans parsel için {APP_GRID_STEP} m ızgara (uygulama) ve 30 m ızgara (rapor); endeks = tahmin / medyan × 100.
- **Çalışma zamanı:** tüm katmanlar sunucuda yerel; GEE veya Google API çağrısı yok.
""")
    for title, path in [("Model karşılaştırması", OUTPUTS / "model_comparison.md"),
                        ("Veri sözlüğü", PROCESSED / "data_dictionary.md")]:
        if path.exists():
            with st.expander(title, expanded=title.startswith("Model")):
                st.markdown(path.read_text(encoding="utf-8"))
    figs = [(OUTPUTS / "figures" / f, cap) for f, cap in [
        ("lisa_map.png", "Global Moran's I ve LISA kümeleri"), ("obs_vs_pred.png", "Gözlenen – tahmin (mekânsal CV)"),
        ("shap_summary.png", "SHAP özet grafiği"), ("grid_maps_30m.png", "30 m tahmin ve endeks haritası")]]
    cols = st.columns(2)
    for i, (p, cap) in enumerate([f for f in figs if f[0].exists()]):
        cols[i % 2].image(str(p), caption=cap, width="stretch")
    st.markdown("**Model versiyonları**")
    st.dataframe(registry_table(MODELS), hide_index=True, width="stretch")
    pub = PROCESSED / "value_points.geojson"
    if pub.exists():
        st.download_button("Değer noktaları (GeoJSON)", pub.read_bytes(), pub.name, "application/geo+json")
    st.info(DISCLAIMER)


{PAGES[0]: page_predict, PAGES[1]: page_search, PAGES[2]: page_scenario, PAGES[3]: page_index,
 PAGES[4]: page_upload, PAGES[5]: page_about}[page]()
st.divider()
st.caption(f"{PROJECT_TITLE} · {', '.join(AUTHORS)} · Danışman: {ADVISOR} · {COURSE}  \n{DISCLAIMER}")
