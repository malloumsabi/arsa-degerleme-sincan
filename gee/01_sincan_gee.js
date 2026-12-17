// =====================================================================
// BSM419 Coğrafi Bilgi Sistemleri — Arsa Değerleme Sistemi (Sincan, Ankara)
// Script Google Earth Engine (Code Editor : https://code.earthengine.google.com)
//
//  1. Limite de Sincan
//  2. Image Sentinel-2 RGB récente + sa date (capture d'écran pour le rapport)
//  3. Export UNE FOIS de toutes les couches de télédétection (GeoTIFF, 30 m)
//     -> ensuite l'application n'appelle plus jamais GEE (backend autonome)
//
// Mode d'emploi : coller ce script, cliquer « Run », lire la Console,
// puis onglet « Tasks » -> « RUN » sur chaque export (dossier Drive : BSM419).
// =====================================================================

// ---------------------------------------------------------------------
// 1. ZONE D'ÉTUDE : district (ilçe) de Sincan
// ---------------------------------------------------------------------
// Limite ACTUELLE (loi 5747 de 2008 : Temelli et Yenikent rattachés à Sincan, ≈ 874 km²).
// FAO GAUL 2015 contient l'ANCIENNE limite (≈ 403 km², sans Temelli) : utilisée seulement en secours.
var gb = ee.FeatureCollection('WM/geoLab/geoBoundaries/600/ADM2')
  .filter(ee.Filter.eq('shapeGroup', 'TUR'))
  .filter(ee.Filter.eq('shapeName', 'Sincan'));
var gaul = ee.FeatureCollection('FAO/GAUL/2015/level2')
  .filter(ee.Filter.eq('ADM0_NAME', 'Turkey'))
  .filter(ee.Filter.eq('ADM2_NAME', 'Sincan'));
print('Sincan — limite actuelle geoBoundaries (doit être 1) :', gb.size());
var sincan = ee.FeatureCollection(ee.Algorithms.If(gb.size().gt(0), gb, gaul));
var district = sincan.geometry();

// Rectangle couvrant toutes les annonces collectées (+ ≈ 3 km) : aucune annonce hors des rasters
var listingsBox = ee.Geometry.Rectangle([32.28, 39.60, 32.62, 40.12]);
var aoi = district.union(listingsBox, 1);
var aoiBuf = aoi.buffer(1000);          // marge pour les moyennes de voisinage
var exportRegion = aoi.buffer(300).bounds();

print('Surface de Sincan (km², attendu ≈ 874) :', district.area(1).divide(1e6));
print('Surface exportée (km²) :', exportRegion.area(1).divide(1e6));
Map.centerObject(aoi, 10);

// Projection commune de toutes les couches : UTM 36N, 30 m
var CRS = 'EPSG:32636';
var proj = ee.Projection(CRS).atScale(30);

// ---------------------------------------------------------------------
// 2. IMAGE SENTINEL-2 RGB RÉCENTE (exigence n°1 du sujet)
// ---------------------------------------------------------------------
var s2All = ee.ImageCollection('COPERNICUS/S2_SR_HARMONIZED')
  .filterBounds(aoi)
  .filterDate('2026-09-01', '2026-12-18');

var best = ee.Image(s2All.filter(ee.Filter.lt('CLOUDY_PIXEL_PERCENTAGE', 20))
  .sort('CLOUDY_PIXEL_PERCENTAGE').first());
var bestDay = ee.Date(ee.Date(best.get('system:time_start')).format('YYYY-MM-dd'));

// Toutes les tuiles du même jour, pour couvrir tout le district
var rgbDay = s2All.filterDate(bestDay, bestDay.advance(1, 'day')).mosaic().clip(aoi);
var rgbVis = {bands: ['B4', 'B3', 'B2'], min: 0, max: 3000};

print('DATE DE L\'IMAGE SENTINEL-2 RGB (à citer dans le rapport) :',
      bestDay.format('YYYY-MM-dd'));
print('Tuiles utilisées ce jour-là :',
      s2All.filterDate(bestDay, bestDay.advance(1, 'day')).aggregate_array('MGRS_TILE'));

Map.addLayer(rgbDay, rgbVis, 'Sentinel-2 RGB (image récente)');
Map.addLayer(ee.Image().paint(sincan, 0, 2), {palette: ['red']}, 'Limite Sincan');

// ---------------------------------------------------------------------
// 3. COUCHES DE TÉLÉDÉTECTION (moyenne dans un rayon de 300 m)
// ---------------------------------------------------------------------
var R = 300; // rayon de voisinage en mètres
function focal(img) {
  return img.reproject(proj).focalMean(R, 'circle', 'meters');
}

// 3a. Indices spectraux : médiane de la saison sans neige (avril–octobre 2026)
function maskS2(img) {
  var scl = img.select('SCL');
  // enlève ombres (3), nuages (8, 9), cirrus (10), neige (11)
  var ok = scl.neq(3).and(scl.neq(8)).and(scl.neq(9)).and(scl.neq(10)).and(scl.neq(11));
  return img.updateMask(ok).divide(10000);
}
var s2Season = ee.ImageCollection('COPERNICUS/S2_SR_HARMONIZED')
  .filterBounds(aoiBuf)
  .filterDate('2026-04-01', '2026-10-31')
  .filter(ee.Filter.lt('CLOUDY_PIXEL_PERCENTAGE', 40));
print('Images S2 dans la médiane avril–octobre 2026 :', s2Season.size());
var s2Med = s2Season.map(maskS2).median().clip(aoiBuf);

var ndvi  = s2Med.normalizedDifference(['B8', 'B4']);   // végétation
var ndbi  = s2Med.normalizedDifference(['B11', 'B8']);  // bâti
var mndwi = s2Med.normalizedDifference(['B3', 'B11']);  // eau

// 3b. Lumières nocturnes VIIRS (radiance moyenne mensuelle, médiane)
var viirsCol = ee.ImageCollection('NOAA/VIIRS/DNB/MONTHLY_V1/VCMSLCFG')
  .filterDate('2025-01-01', '2026-12-01')
  .select('avg_rad');
print('Mois VIIRS utilisés :', viirsCol.size(),
      viirsCol.aggregate_array('system:index'));
var viirs = viirsCol.median().resample('bilinear').reproject(proj);

// 3c. Relief : SRTM 30 m
var dem = ee.Image('USGS/SRTMGL1_003').select('elevation');
var elevation = dem.resample('bilinear').reproject(proj);
var slope = ee.Terrain.slope(dem).reproject(proj);   // en degrés

// 3d. Occupation du sol : ESA WorldCover 2021 (10 m)
var wc = ee.ImageCollection('ESA/WorldCover/v200').first().select('Map');
var lcClass   = wc.reproject(proj);                  // classe au point (10=arbres, 40=cultures, 50=bâti...)
var builtFrac = focal(wc.eq(50));                    // part de bâti dans 300 m
var cropFrac  = focal(wc.eq(40));                    // part de cultures dans 300 m
var greenFrac = focal(wc.eq(10).or(wc.eq(30)));      // part arbres + prairies dans 300 m

// 3e. Bâti et évolution du bâti : GHSL (JRC) 2010 -> 2020
var ghsl2020 = ee.Image('JRC/GHSL/P2023A/GHS_BUILT_S/2020').select('built_surface');
var ghsl2010 = ee.Image('JRC/GHSL/P2023A/GHS_BUILT_S/2010').select('built_surface');
var ghslBuilt  = focal(ghsl2020.divide(10000));               // fraction bâtie (cellule 100 m)
var ghslChange = focal(ghsl2020.subtract(ghsl2010).divide(10000));

// 3f. Pile finale (une bande par variable), découpée sur Sincan + 300 m
var stack = ee.Image.cat([
    focal(ndvi), focal(ndbi), focal(mndwi),
    viirs, elevation, slope, lcClass,
    builtFrac, cropFrac, greenFrac, ghslBuilt, ghslChange
  ]).rename([
    'ndvi_300', 'ndbi_300', 'mndwi_300',
    'viirs_rad', 'elevation_m', 'slope_deg', 'lc_class',
    'built_frac_300', 'crop_frac_300', 'green_frac_300',
    'ghsl_built_300', 'ghsl_change_300'
  ]).toFloat().clip(exportRegion);

print('Bandes exportées :', stack.bandNames());

// Aperçu (pour des captures d'écran du rapport)
Map.addLayer(stack.select('ndvi_300'), {min: 0, max: 0.6, palette: ['white', 'green']}, 'NDVI 300 m', false);
Map.addLayer(stack.select('ndbi_300'), {min: -0.3, max: 0.2, palette: ['white', 'brown']}, 'NDBI 300 m', false);
Map.addLayer(stack.select('viirs_rad'), {min: 0, max: 40, palette: ['black', 'yellow']}, 'VIIRS', false);
Map.addLayer(stack.select('built_frac_300'), {min: 0, max: 1, palette: ['white', 'red']}, 'Part de bâti', false);

// ---------------------------------------------------------------------
// 4. EXPORTS VERS GOOGLE DRIVE (dossier BSM419)
// ---------------------------------------------------------------------
// 4a. Toutes les variables de télédétection, en entiers 16 bits pour un fichier léger
//     valeur stockée = valeur réelle × facteur (le code Python divise par le même facteur)
//     -32768 = pas de donnée
var FACTORS = [10000, 10000, 10000, 100, 1, 100, 1, 10000, 10000, 10000, 10000, 10000];
var stackInt = stack.multiply(ee.Image.constant(FACTORS).rename(stack.bandNames()))
  .round().clamp(-32767, 32767).unmask(-32768).toInt16();

Export.image.toDrive({
  image: stackInt,
  description: 'sincan_features_30m',
  folder: 'BSM419',
  fileNamePrefix: 'sincan_features_30m',
  region: exportRegion,
  crs: CRS,
  scale: 30,
  maxPixels: 1e10,
  fileFormat: 'GeoTIFF',
  formatOptions: {cloudOptimized: true, noData: -32768}
});

// 4b. Limite de Sincan (GeoJSON)
Export.table.toDrive({
  collection: sincan,
  description: 'sincan_boundary',
  folder: 'BSM419',
  fileNamePrefix: 'sincan_boundary',
  fileFormat: 'GeoJSON'
});

// 4c. Image RGB en couleurs (8 bits, 20 m) : fond de carte hors ligne pour l'app
Export.image.toDrive({
  image: rgbDay.visualize(rgbVis),
  description: 'sincan_s2_rgb_20m',
  folder: 'BSM419',
  fileNamePrefix: 'sincan_s2_rgb_20m',
  region: exportRegion,
  crs: CRS,
  scale: 20,
  maxPixels: 1e10,
  fileFormat: 'GeoTIFF'
});
