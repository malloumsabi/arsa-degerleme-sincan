# Karar Destek için CBS ve Makine Öğrenmesi Tabanlı Arsa Değerleme Sistemi

- **Çalışma alanı:** Sincan, Ankara
- **Ders:** CME434 Coğrafi Bilgi Sistemleri, Karabük Üniversitesi
- **Hazırlayan:** Malloum Soultan Sabi — 2110205677
- **Danışman:** Dr. Öğr. Üyesi Sohaib K. M. Abujayyab
- **Canlı uygulama:** https://arsa-degerleme-sincan.streamlit.app/
- **GitHub:** https://github.com/malloumsabi/arsa-degerleme-sincan
- **Zenodo DOI:** [![DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.25362615.svg)](https://doi.org/10.5281/zenodo.25362615)

---

## 1. Amaç

Sincan ilçesindeki satılık arsaların birim değerini (TL/m²) tahmin eden ve karar vericiye yardımcı olan bir web CBS
uygulaması geliştirmek. Sistem; elle toplanan ilanları, Google Earth Engine'den alınan uzaktan algılama
değişkenlerini ve OpenStreetMap uzaklıklarını birleştirir, üç makine öğrenmesi modelini mekânsal blok çapraz doğrulama
ile karşılaştırır ve sonuçları harita üzerinde sunar.

## 2. Uygulamanın işlevleri

| İşlev | Açıklama |
|---|---|
| Nokta / ilan tahmini | Haritaya tıklanan nokta veya girilen koordinat için TL/m², toplam değer ve %80 aralık |
| Adil fiyat kontrolü | İlan fiyatı tahminle karşılaştırılır: ±%15 eşiğe göre **ucuz / makul / pahalı** |
| Bütçeye göre arama | Bütçe, m², imar ve tapuya göre uygun bölgeler; raylı sistem, ana yol, sanayi ve eğim filtreleri |
| Senaryo analizi | Emsal değişikliği, yeni metro istasyonu, yeni park → değer değişimi haritası |
| Fiyat endeksi haritası | Sincan medyanı = 100 |
| Veri yükleme | CSV / GeoJSON yükleme ve doğrulama (sütunlar, sınır, fiyat aralığı, tekrarlar) |
| Yeniden eğitim | Önce / sonra doğruluk tablosu, versiyon numarası ve tarih (`models/registry.json`) |
| İndirme | Tahminler, uygun bölgeler, endeks ve senaryo GeoTIFF'leri, doğrulama raporu, yeni model |

Bütün katmanlar sunucuda yerel olarak saklanır (`data/layers`, `data/processed`, `models`). Çalışma sırasında GEE veya
Google API'si çağrılmaz; OpenStreetMap altlık haritası isteğe bağlıdır.

## 3. Veri

| Veri | Kaynak | Tarih | Çözünürlük |
|---|---|---|---|
| Satılık arsa ilanları (elle) | sahibinden.com | Aralık 2026 | nokta |
| Parsel konumu | TKGM Parsel Sorgu | Aralık 2026 | parsel merkezi |
| NDVI, NDBI, MNDWI | Sentinel-2 L2A (GEE) | Nisan–Ekim 2026 medyanı | 10–20 m → 30 m |
| Gece ışıkları | NOAA VIIRS DNB (GEE) | 2025–2026 | ≈463 m → 30 m |
| Yükseklik, eğim | SRTM (GEE) | 2000 | 30 m |
| Arazi örtüsü | ESA WorldCover v200 (GEE) | 2021 | 10 m → 30 m |
| Yapılaşma ve değişimi | JRC GHSL P2023A (GEE) | 2010, 2020 | 100 m → 30 m |
| Yollar, raylı sistem, okul, hastane, park, su, sanayi, AVM | OpenStreetMap (osmnx) | bkz. veri sözlüğü | vektör |

Değişkenlerin tam listesi: [`data/processed/data_dictionary.md`](data/processed/data_dictionary.md).

**Veri gizliliği:** İlanlar bot kullanılmadan elle toplanmıştır; satıcı adı ve telefonu kaydedilmemiştir. GitHub'da yalnızca
model değişkenleri (koordinat, fiyat, m², imar, tarih…) ve anonim nokta numaraları (P001…) yayımlanır. İlan URL'leri,
ilan numaraları ve ada/parsel bilgileri raporun gizli ekindedir (`data/private/` depoya eklenmez).

## 4. Yöntem

1. **Değer noktaları** — `src/clean_listings.py`: birim fiyat, sınıfların uyumlaştırılması, kontrol bayrakları, EPSG:32636 koordinatları.
2. **Mekânsal otokorelasyon** — `src/spatial_stats.py`: Global Moran's I ve LISA (k = 6 komşu, 9999 permütasyon).
3. **Değişkenler** — `src/features.py`: eğitim, ızgara ve uygulama için **tek** fonksiyon (raster örnekleme + OSM uzaklıkları).
4. **Modeller** — `src/train.py`: Random Forest, XGBoost, LightGBM; log(TL/m²) hedefi; iç içe **mekânsal blok çapraz doğrulama**
   (k-means blokları + GroupKFold) ile hiperparametre ayarı; karşılaştırma için rastgele CV; SHAP.
5. **Tahmin haritası** — `src/predict.py`: referans parsel (500 m², konut, müstakil) için 30 m ızgara ve fiyat endeksi.

## 5. Sonuçlar

**Veri:** 38 ilan toplandı; 2'si (kat irtifakı / daire karşılığı hisse) çıkarıldı → **36 değer noktası**, ilan tarihleri
05–17.12.2026. Medyan birim fiyat 4.170 TL/m² (konut 10.069, villa 4.527, tarla 2.384, bağ-bahçe 1.064 TL/m²).
Sentinel-2 görüntü tarihi: **12.09.2026** (36SVJ, 36TVK); mevsimlik medyan 70 görüntü; OSM verisi 18.12.2026.

**Mekânsal otokorelasyon:** Global Moran's I = **0,398** (log TL/m², k = 6, p = 0,0003). LISA: Mevlana/Fatih ve
Yenipeçenek'te yüksek–yüksek (HH), Temelli'nin güneyinde düşük–düşük (LL) kümeler → mekânsal blok doğrulaması gereklidir.

**Model karşılaştırması** (iç içe mekânsal blok çapraz doğrulama, 7 k-means bloğu, 5 kat; hata TL/m²):

| Model | R² | RMSE | MAE | R² (rastgele CV, iyimser) |
|---|---|---|---|---|
| Referans (medyan) | −0,47 | 6.929 | 5.418 | — |
| Random Forest | 0,17 | 5.208 | 3.841 | 0,59 |
| XGBoost | 0,28 | 4.848 | 3.453 | 0,61 |
| **LightGBM** | **0,49** | **4.084** | **3.202** | 0,58 |

Seçilen model: **LightGBM (v1, 18.12.2026)**. Rastgele CV'nin daha yüksek R² vermesi, mekânsal otokorelasyonun
performansı yapay olarak şişirdiğini gösterir; raporlanan değerler mekânsal blok değerleridir.

**SHAP — en etkili değişkenler:** hastaneye uzaklık, NDBI (yapılaşma), su kaynağına uzaklık, parsel alanı (büyük
parselde birim fiyat düşer), Kızılay'a uzaklık, parka ve okula uzaklık. Kent merkezine ve hizmetlere yakınlık ile
yapılaşma yoğunluğu değeri artırır.

**Harita:** 30 m ızgarada (958.712 hücre) referans parsel (500 m², konut, müstakil) için medyan 3.247 TL/m²;
%5–%95 aralığı 1.088–13.472 TL/m². Endeks haritasında Sincan merkezi–Yenikent hattı 300–500, Temelli'nin güney ve
batısı 25–50 düzeyindedir. Dosyalar: `outputs/pred_tl_m2_30m.tif`, `outputs/price_index_30m.tif`.

**Sınırlılıklar:** Örneklem küçüktür (36 nokta; hedef 300); fiyatlar talep edilen fiyatlardır; hisseli satışlar ve
eksik emsal bilgisi (%50) belirsizliği artırır. Tahmin aralıkları bu nedenle geniştir (%80 aralık ≈ tahminin 0,26–2,5 katı).
Yeni ilanlar uygulamadaki **Veri yükle & yeniden eğit** sayfasıyla eklenebilir.

## 6. Klasör yapısı

```
app.py                      Streamlit uygulaması
src/                        veri hazırlama, değişkenler, modeller, tahmin
gee/01_sincan_gee.js        Google Earth Engine dışa aktarımı (bir kez çalıştırılır)
notebooks/02_osm_sincan.ipynb  OSM katmanları (Colab)
data/layers/                GEE raster yığını, OSM GeoPackage, Sincan sınırı
data/processed/             value_points (CSV/GeoJSON/GPKG/SHP), regression_dataset.csv, data_dictionary.md
models/                     eğitilmiş modeller + registry.json (versiyon ve tarih)
outputs/                    karşılaştırma tablosu, SHAP, LISA, 30 m haritalar
```

## 7. Kurulum ve çalıştırma

```bash
pip install -r requirements.txt
streamlit run app.py
```

Tüm zinciri yeniden üretmek için (gizli `data/private/` klasörü gerekir): `./run_pipeline.sh`

## 8. Sorumluluk reddi

Bu çalışma bir ders projesidir. Tahminler sınırlı sayıda ilanın talep edilen fiyatlarına ve açık verilere dayanır;
resmî bir gayrimenkul değerleme raporunun yerine geçmez ve yatırım tavsiyesi değildir.

## Lisans

Kod: MIT. Açık veri kaynaklarının kendi lisansları geçerlidir (OpenStreetMap: ODbL; Copernicus Sentinel verileri;
ESA WorldCover: CC BY 4.0; JRC GHSL; NOAA VIIRS; NASA SRTM).
