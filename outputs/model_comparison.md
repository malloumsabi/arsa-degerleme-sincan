| model             | cv                 |     R2 |   RMSE_TL_m2 |   MAE_TL_m2 |   MAPE_% |   R2_log |
|:------------------|:-------------------|-------:|-------------:|------------:|---------:|---------:|
| Referans (medyan) | mekânsal blok      | -0.131 |         5063 |        3291 |    148.2 |   -0.04  |
| RandomForest      | mekânsal blok      |  0.191 |         4284 |        2708 |     78.8 |    0.344 |
| RandomForest      | rastgele (iyimser) |  0.589 |         3053 |        1931 |     73.4 |    0.568 |
| XGBoost           | mekânsal blok      |  0.256 |         4109 |        2613 |     68   |    0.387 |
| XGBoost           | rastgele (iyimser) |  0.624 |         2918 |        1913 |     64.9 |    0.629 |
| LightGBM          | mekânsal blok      |  0.238 |         4157 |        2659 |     75.2 |    0.379 |
| LightGBM          | rastgele (iyimser) |  0.595 |         3032 |        1838 |     60.9 |    0.64  |