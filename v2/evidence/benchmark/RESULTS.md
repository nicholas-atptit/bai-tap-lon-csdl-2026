# Benchmark results (generated 2026-12-18 16:11 UTC)

Engine: SQL Server 17.0.1165.4 Standard Developer Edition (64-bit); WARM cache; median of 5 runs after 1 warm-up; one machine, one execution per configuration.
Logical reads are deterministic page counts; elapsed ms is wall-clock and noisy for small values.

## Scale 10k: 10,000 price rows, 2,800 predictions, 500 membership rows (load 1.8 s)

| Query | What | Target index | ALL_INDEXES | WITHOUT_IX_DailyPrice_Date | WITHOUT_IX_DailyPrice_Batch | WITHOUT_IX_IndexMembership_Stock | WITHOUT_IX_ModelRun_Model | WITHOUT_IX_Prediction_Date |
|---|---|---|---|---|---|---|---|---|
| B1 | Point lookup (dataset, stock, date) | PK_DailyPrice | 2 reads / 0 ms | 2 reads / 0 ms | 2 reads / 0 ms | 2 reads / 0 ms | 2 reads / 0 ms | 2 reads / 0 ms |
| B2 | One stock's 30-session history | PK_DailyPrice | 2 reads / 0 ms | 2 reads / 0 ms | 2 reads / 0 ms | 2 reads / 0 ms | 2 reads / 0 ms | 2 reads / 0 ms |
| B3 | Cross-section: every stock on one date | IX_DailyPrice_Date | 2 reads / 0 ms | 96 reads / 1 ms | 2 reads / 0 ms | 2 reads / 0 ms | 2 reads / 0 ms | 2 reads / 0 ms |
| B4 | 10-session window, per-stock average close | IX_DailyPrice_Date | 8 reads / 0 ms | 96 reads / 1 ms | 7 reads / 0 ms | 7 reads / 0 ms | 7 reads / 0 ms | 7 reads / 0 ms |
| B5 | Ledger check: rows of one batch | IX_DailyPrice_Batch | 31 reads / 2 ms | 31 reads / 3 ms | 98 reads / 1 ms | 31 reads / 2 ms | 31 reads / 3 ms | 31 reads / 0 ms |
| B6 | Membership of one stock (all its intervals) | IX_IndexMembership_Stock | 2 reads / 0 ms | 2 reads / 0 ms | 2 reads / 0 ms | 5 reads / 0 ms | 2 reads / 0 ms | 2 reads / 0 ms |
| B7 | Runs of one model | IX_ModelRun_Model | 2 reads / 0 ms | 2 reads / 0 ms | 2 reads / 0 ms | 2 reads / 0 ms | 2 reads / 0 ms | 2 reads / 0 ms |
| B8 | Forecasts of one origin date (all runs, all stocks) | IX_Prediction_Date | 3 reads / 0 ms | 3 reads / 0 ms | 3 reads / 0 ms | 3 reads / 0 ms | 3 reads / 0 ms | 20 reads / 0 ms |
| B9 | Run scorecard with exclusion accounting (fn_ModelPerformance) | ALL (join workload) | 11337 reads / 28 ms | 11337 reads / 24 ms | 11337 reads / 29 ms | 11337 reads / 27 ms | 11337 reads / 28 ms | 11550 reads / 26 ms |
| B10 | Pairwise comparison inputs (fn_EligiblePredictions, both runs) | ALL (join workload) | 11329 reads / 19 ms | 11329 reads / 16 ms | 11329 reads / 17 ms | 11329 reads / 14 ms | 11329 reads / 18 ms | 11542 reads / 29 ms |

Plans (physical operators / indexes) under ALL_INDEXES: B1: PK_DailyPrice; B2: PK_DailyPrice; B3: IX_DailyPrice_Date; B4: IX_DailyPrice_Date; B5: IX_DailyPrice_Batch,UQ_ImportBatch_DatasetBatch; B6: IX_IndexMembership_Stock; B7: PK_ModelRun; B8: IX_Prediction_Date; B9: IX_DailyPrice_Date,IX_Prediction_Date,PK_Dataset,PK_ForecastOrigin,PK_ModelRun,PK_TargetDefinition; B10: IX_DailyPrice_Date,IX_Prediction_Date,PK_Dataset,PK_ForecastOrigin,PK_ModelRun

Write cost, 10,000 price rows inserted: all indexes 0.219 s; the two DailyPrice indexes disabled 0.189 s.

Index sizes (MB): DailyPrice.IX_DailyPrice_Batch=0.24, DailyPrice.IX_DailyPrice_Date=0.49, DailyPrice.PK_DailyPrice=0.79, IndexMembership.IX_IndexMembership_Stock=0.03, IndexMembership.PK_IndexMembership=0.04, ModelRun.IX_ModelRun_Model=0.02, ModelRun.PK_ModelRun=0.02, ModelRun.UQ_ModelRun_Code=0.02, Prediction.IX_Prediction_Date=0.12, Prediction.PK_Prediction=0.16

## Scale 100k: 100,000 price rows, 34,000 predictions, 2,500 membership rows (load 4.6 s)

| Query | What | Target index | ALL_INDEXES | WITHOUT_IX_DailyPrice_Date | WITHOUT_IX_DailyPrice_Batch | WITHOUT_IX_IndexMembership_Stock | WITHOUT_IX_ModelRun_Model | WITHOUT_IX_Prediction_Date |
|---|---|---|---|---|---|---|---|---|
| B1 | Point lookup (dataset, stock, date) | PK_DailyPrice | 3 reads / 0 ms | 3 reads / 0 ms | 3 reads / 0 ms | 3 reads / 0 ms | 3 reads / 0 ms | 3 reads / 0 ms |
| B2 | One stock's 30-session history | PK_DailyPrice | 3 reads / 0 ms | 3 reads / 0 ms | 3 reads / 0 ms | 3 reads / 0 ms | 3 reads / 0 ms | 3 reads / 0 ms |
| B3 | Cross-section: every stock on one date | IX_DailyPrice_Date | 9 reads / 0 ms | 941 reads / 8 ms | 6 reads / 0 ms | 6 reads / 0 ms | 6 reads / 0 ms | 6 reads / 0 ms |
| B4 | 10-session window, per-stock average close | IX_DailyPrice_Date | 43 reads / 1 ms | 941 reads / 11 ms | 25 reads / 1 ms | 25 reads / 1 ms | 25 reads / 1 ms | 25 reads / 1 ms |
| B5 | Ledger check: rows of one batch | IX_DailyPrice_Batch | 265 reads / 6 ms | 265 reads / 6 ms | 943 reads / 12 ms | 265 reads / 6 ms | 265 reads / 7 ms | 265 reads / 3 ms |
| B6 | Membership of one stock (all its intervals) | IX_IndexMembership_Stock | 2 reads / 0 ms | 2 reads / 0 ms | 2 reads / 0 ms | 17 reads / 0 ms | 2 reads / 0 ms | 2 reads / 0 ms |
| B7 | Runs of one model | IX_ModelRun_Model | 2 reads / 0 ms | 2 reads / 0 ms | 2 reads / 0 ms | 2 reads / 0 ms | 2 reads / 0 ms | 2 reads / 0 ms |
| B8 | Forecasts of one origin date (all runs, all stocks) | IX_Prediction_Date | 10 reads / 1 ms | 10 reads / 0 ms | 10 reads / 0 ms | 10 reads / 2 ms | 10 reads / 0 ms | 155 reads / 2 ms |
| B9 | Run scorecard with exclusion accounting (fn_ModelPerformance) | ALL (join workload) | 209288 reads / 336 ms | 209288 reads / 402 ms | 209288 reads / 330 ms | 209288 reads / 344 ms | 209288 reads / 306 ms | 209288 reads / 314 ms |
| B10 | Pairwise comparison inputs (fn_EligiblePredictions, both runs) | ALL (join workload) | 209280 reads / 560 ms | 209280 reads / 649 ms | 209280 reads / 590 ms | 209280 reads / 553 ms | 209280 reads / 527 ms | 209280 reads / 526 ms |

Plans (physical operators / indexes) under ALL_INDEXES: B1: PK_DailyPrice; B2: PK_DailyPrice; B3: IX_DailyPrice_Date; B4: IX_DailyPrice_Date; B5: IX_DailyPrice_Batch,UQ_ImportBatch_DatasetBatch; B6: IX_IndexMembership_Stock; B7: PK_ModelRun; B8: IX_Prediction_Date; B9: IX_DailyPrice_Date,PK_Dataset,PK_ForecastOrigin,PK_ModelRun,PK_Prediction,PK_TargetDefinition; B10: IX_DailyPrice_Date,PK_Dataset,PK_ForecastOrigin,PK_ModelRun,PK_Prediction

Write cost, 10,100 price rows inserted: all indexes 0.171 s; the two DailyPrice indexes disabled 0.301 s.

Index sizes (MB): DailyPrice.IX_DailyPrice_Batch=2.07, DailyPrice.IX_DailyPrice_Date=5.59, DailyPrice.PK_DailyPrice=7.39, IndexMembership.IX_IndexMembership_Stock=0.07, IndexMembership.PK_IndexMembership=0.13, ModelRun.IX_ModelRun_Model=0.02, ModelRun.PK_ModelRun=0.02, ModelRun.UQ_ModelRun_Code=0.02, Prediction.IX_Prediction_Date=1.6, Prediction.PK_Prediction=1.21

## Scale 1m: 1,000,000 price rows, 388,000 predictions, 5,000 membership rows (load 28.2 s)

| Query | What | Target index | ALL_INDEXES | WITHOUT_IX_DailyPrice_Date | WITHOUT_IX_DailyPrice_Batch | WITHOUT_IX_IndexMembership_Stock | WITHOUT_IX_ModelRun_Model | WITHOUT_IX_Prediction_Date |
|---|---|---|---|---|---|---|---|---|
| B1 | Point lookup (dataset, stock, date) | PK_DailyPrice | 3 reads / 0 ms | 3 reads / 0 ms | 3 reads / 0 ms | 3 reads / 0 ms | 3 reads / 0 ms | 3 reads / 0 ms |
| B2 | One stock's 30-session history | PK_DailyPrice | 4 reads / 0 ms | 4 reads / 0 ms | 4 reads / 0 ms | 4 reads / 0 ms | 4 reads / 0 ms | 4 reads / 0 ms |
| B3 | Cross-section: every stock on one date | IX_DailyPrice_Date | 11 reads / 0 ms | 5828 reads / 20 ms | 8 reads / 0 ms | 8 reads / 0 ms | 8 reads / 0 ms | 8 reads / 0 ms |
| B4 | 10-session window, per-stock average close | IX_DailyPrice_Date | 65 reads / 3 ms | 9596 reads / 29 ms | 46 reads / 2 ms | 46 reads / 3 ms | 46 reads / 2 ms | 46 reads / 3 ms |
| B5 | Ledger check: rows of one batch | IX_DailyPrice_Batch | 2618 reads / 79 ms | 2618 reads / 62 ms | 9598 reads / 62 ms | 2610 reads / 77 ms | 2610 reads / 68 ms | 2610 reads / 75 ms |
| B6 | Membership of one stock (all its intervals) | IX_IndexMembership_Stock | 2 reads / 0 ms | 2 reads / 0 ms | 2 reads / 0 ms | 31 reads / 0 ms | 2 reads / 0 ms | 2 reads / 0 ms |
| B7 | Runs of one model | IX_ModelRun_Model | 2 reads / 0 ms | 2 reads / 0 ms | 2 reads / 0 ms | 2 reads / 0 ms | 2 reads / 0 ms | 2 reads / 0 ms |
| B8 | Forecasts of one origin date (all runs, all stocks) | IX_Prediction_Date | 15 reads / 1 ms | 15 reads / 1 ms | 15 reads / 1 ms | 15 reads / 1 ms | 15 reads / 1 ms | 1695 reads / 37 ms |
| B9 | Run scorecard with exclusion accounting (fn_ModelPerformance) | ALL (join workload) | 2331856 reads / 3115 ms | 2331856 reads / 4176 ms | 2331856 reads / 3395 ms | 2331856 reads / 3261 ms | 2331856 reads / 3108 ms | 2657237 reads / 6811 ms |
| B10 | Pairwise comparison inputs (fn_EligiblePredictions, both runs) | ALL (join workload) | 2331848 reads / 2250 ms | 2331848 reads / 2927 ms | 2331848 reads / 2385 ms | 2331848 reads / 2199 ms | 2331848 reads / 2336 ms | 2657229 reads / 27204 ms |

Plans (physical operators / indexes) under ALL_INDEXES: B1: PK_DailyPrice; B2: PK_DailyPrice; B3: IX_DailyPrice_Date; B4: IX_DailyPrice_Date; B5: IX_DailyPrice_Batch,UQ_ImportBatch_DatasetBatch; B6: IX_IndexMembership_Stock; B7: PK_ModelRun; B8: IX_Prediction_Date; B9: IX_DailyPrice_Date,IX_Prediction_Date,PK_Dataset,PK_ForecastOrigin,PK_ModelRun,PK_TargetDefinition; B10: IX_DailyPrice_Date,IX_Prediction_Date,PK_Dataset,PK_ForecastOrigin,PK_ModelRun

Write cost, 10,100 price rows inserted: all indexes 0.162 s; the two DailyPrice indexes disabled 0.085 s.

Index sizes (MB): DailyPrice.IX_DailyPrice_Batch=20.45, DailyPrice.IX_DailyPrice_Date=45.73, DailyPrice.PK_DailyPrice=73.46, IndexMembership.IX_IndexMembership_Stock=0.12, IndexMembership.PK_IndexMembership=0.24, ModelRun.IX_ModelRun_Model=0.02, ModelRun.PK_ModelRun=0.02, ModelRun.UQ_ModelRun_Code=0.02, Prediction.IX_Prediction_Date=14.84, Prediction.PK_Prediction=13.24
