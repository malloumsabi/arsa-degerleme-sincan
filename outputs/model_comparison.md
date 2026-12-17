| model             | cv                 |     R2 |   RMSE_TL_m2 |   MAE_TL_m2 |   MAPE_% |   R2_log |
|:------------------|:-------------------|-------:|-------------:|------------:|---------:|---------:|
| Referans (medyan) | mekânsal blok      | -0.472 |         6929 |        5418 |    206.5 |   -0.434 |
| RandomForest      | mekânsal blok      |  0.168 |         5208 |        3841 |    107.9 |    0.222 |
| RandomForest      | rastgele (iyimser) |  0.588 |         3665 |        2394 |     68.7 |    0.597 |
| XGBoost           | mekânsal blok      |  0.279 |         4848 |        3453 |     80.6 |    0.444 |
| XGBoost           | rastgele (iyimser) |  0.611 |         3562 |        2540 |     65.7 |    0.632 |
| LightGBM          | mekânsal blok      |  0.489 |         4084 |        3202 |     96.4 |    0.392 |
| LightGBM          | rastgele (iyimser) |  0.575 |         3723 |        2590 |     51.4 |    0.695 |