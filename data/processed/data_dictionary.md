# Veri sözlüğü — regression_dataset.csv

Proje: Karar Destek için CBS ve Makine Öğrenmesi Tabanlı Arsa Değerleme Sistemi (Sincan, Ankara)

Koordinat sistemi: EPSG:32636 (WGS 84 / UTM 36N). Eksik değer: boş hücre.

| Değişken | Açıklama | Kaynak | Tarih | Çözünürlük / yöntem | Birim |
|---|---|---|---|---|---|
| ilan_no | Anonim nokta numarası (P001…); gerçek İlan No raporun gizli ekinde | — | — | — | — |
| lat, lon | Parsel merkezi koordinatı | TKGM Parsel Sorgu (parselsorgu.tkgm.gov.tr) | toplama tarihi | nokta | derece (WGS 84) |
| x, y | Projeksiyonlu koordinat | hesaplanmış | — | — | m (UTM 36N, EPSG:32636) |
| unit_tl_m2 | İlan fiyatı / alan; hedef değişken (log alınarak modellenir) | sahibinden.com ilanı | ilan tarihi | — | TL/m² |
| m2, log_m2 | Parsel (veya satılan hisse) alanı ve logaritması | ilan | ilan tarihi | — | m² |
| emsal | Emsal (KAKS); belirtilmemişse boş | ilan | ilan tarihi | — | oran |
| gabari | Azami bina yüksekliği; belirtilmemişse boş | ilan | ilan tarihi | — | m |
| gabari_serbest | Gabari "serbest" ise 1 | ilan | ilan tarihi | — | 0/1 |
| hobi_bahcesi | Hobi bahçesi ilanı ise 1 | elle kontrol | — | — | 0/1 |
| yapi_fiyata_dahil | Fiyata yapı dahil ise 1 | elle kontrol | — | — | 0/1 |
| imar_* | İmar göstergeleri: konut, villa, ticari, ticari_konut, sanayi, tarla, bag_bahce | ilan | ilan tarihi | — | 0/1 |
| tapu_* | Tapu göstergeleri: mustakil, hisseli, kooperatif_hisseli | ilan | ilan tarihi | — | 0/1 |
| ndvi_300 | Bitki indeksi (B8−B4)/(B8+B4) | Sentinel-2 L2A medyanı (COPERNICUS/S2_SR_HARMONIZED), bulutlar SCL ile maskelendi | Nisan–Ekim 2026 | 10 m; 300 m odak ortalaması; 30 m ızgara (EPSG:32636) | indeks |
| ndbi_300 | Yapılaşma indeksi (B11−B8)/(B11+B8) | Sentinel-2 L2A medyanı (COPERNICUS/S2_SR_HARMONIZED), bulutlar SCL ile maskelendi | Nisan–Ekim 2026 | 20 m; 300 m odak ortalaması; 30 m ızgara (EPSG:32636) | indeks |
| mndwi_300 | Su indeksi (B3−B11)/(B3+B11) | Sentinel-2 L2A medyanı (COPERNICUS/S2_SR_HARMONIZED), bulutlar SCL ile maskelendi | Nisan–Ekim 2026 | 20 m; 300 m odak ortalaması; 30 m ızgara (EPSG:32636) | indeks |
| viirs_rad | Gece ışığı (aylık ortalama radyansın medyanı) | NOAA VIIRS DNB VCMSLCFG | 2025–2026 (21 ay) | ≈ 463 m; bilineer → 30 m | nW/cm²/sr |
| elevation_m | Yükseklik | SRTM 1″ (USGS/SRTMGL1_003) | 2000 | 30 m | m |
| slope_deg | Eğim | SRTM 1″ (ee.Terrain.slope) | 2000 | 30 m | derece |
| built_frac_300 | Yapılaşmış alan payı (sınıf 50) | ESA WorldCover v200 | 2021 | 10 m; 300 m odak ortalaması; 30 m ızgara (EPSG:32636) | 0–1 |
| crop_frac_300 | Tarım alanı payı (sınıf 40) | ESA WorldCover v200 | 2021 | 10 m; 300 m odak ortalaması; 30 m ızgara (EPSG:32636) | 0–1 |
| green_frac_300 | Ağaç + çayır payı (sınıf 10, 30) | ESA WorldCover v200 | 2021 | 10 m; 300 m odak ortalaması; 30 m ızgara (EPSG:32636) | 0–1 |
| ghsl_built_300 | Yapılaşmış yüzey oranı | JRC GHSL P2023A (GHS_BUILT_S) | 2020 | 100 m; 300 m odak ortalaması; 30 m ızgara (EPSG:32636) | 0–1 |
| ghsl_change_300 | Yapılaşma artışı | JRC GHSL P2023A (GHS_BUILT_S) | 2010 → 2020 | 100 m; 300 m odak ortalaması; 30 m ızgara (EPSG:32636) | Δ oran |
| dist_main_road_m | En yakın ana yola uzaklık (motorway–secondary) | OpenStreetMap (osmnx) | 2026-12-18 | vektör | m |
| dist_rail_station_m | En yakın raylı sistem istasyonuna uzaklık | OpenStreetMap (osmnx) | 2026-12-18 | vektör | m |
| dist_bus_stop_m | En yakın otobüs durağına uzaklık | OpenStreetMap (osmnx) | 2026-12-18 | vektör | m |
| n_bus_stops_500m | 500 m içindeki otobüs durağı sayısı | OpenStreetMap (osmnx) | 2026-12-18 | vektör | adet |
| dist_school_m | En yakın okula uzaklık (okul, üniversite, anaokulu) | OpenStreetMap (osmnx) | 2026-12-18 | vektör | m |
| dist_hospital_m | En yakın hastane / kliniğe uzaklık | OpenStreetMap (osmnx) | 2026-12-18 | vektör | m |
| dist_park_m | En yakın park / bahçe / oyun alanına uzaklık | OpenStreetMap (osmnx) | 2026-12-18 | vektör | m |
| dist_water_m | En yakın akarsu / su yüzeyine uzaklık | OpenStreetMap (osmnx) | 2026-12-18 | vektör | m |
| dist_industrial_m | En yakın sanayi alanına uzaklık | OpenStreetMap (osmnx) | 2026-12-18 | vektör | m |
| dist_mall_m | En yakın AVM'ye uzaklık | OpenStreetMap (osmnx) | 2026-12-18 | vektör | m |
| dist_sincan_center_m | Sincan Belediyesi'ne uzaklık | OSM Nominatim | 2026-12-18 | vektör | m |
| dist_kizilay_m | Kızılay Meydanı'na uzaklık | OSM Nominatim | 2026-12-18 | vektör | m |

İlanlar sahibinden.com'dan elle toplanmıştır (bot kullanılmamıştır); satıcı adı ve telefon numarası kaydedilmemiştir. İlan URL'leri ve gerçek ilan numaraları raporun gizli ekindedir, depoda yayımlanmaz.
