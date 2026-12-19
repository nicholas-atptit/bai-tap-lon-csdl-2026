# Verification of the operational database `MarketLab`

Run 2026-12-20T06:42:44 against http://127.0.0.1:8010.

Result: PASS 24, FAIL 0, BLOCKED 0, NOT RUN 0, NOT APPLICABLE 0

| Area | Check | Status | Measured |
|---|---|---|---|
| environment | application and database | PASS | MarketLab on SQL Server 17.0.1165.4, app 3.0.0 |
| data provenance | every stored price came from a provider synchronization | PASS | DNSE_EOD/PROVIDER/PROVIDER_SYNC: 60583 |
| data provenance | no synthetic or demonstration dataset exists | PASS | DNSE_EOD, USER_UPLOADS |
| data provenance | user-upload dataset holds no rows | PASS | 0 rows |
| data provenance | staging table is empty | PASS | 0 rows |
| data provenance | no test instrument | PASS | 0 matches |
| integrity | all foreign keys and checks are enabled and trusted | PASS | 0 exceptions |
| integrity | DBCC CHECKCONSTRAINTS finds no violating row | PASS | 0 violations |
| integrity | every price falls on a recorded trading session | PASS | 0 rows off calendar |
| security | ml_reader is neither sysadmin nor db_owner | PASS | sysadmin=0, db_owner=0 |
| security | ml_operator is neither sysadmin nor db_owner | PASS | sysadmin=0, db_owner=0 |
| coursework | minimum object counts | PASS | tables=22, business_views=9, stored_procedures=11, functions=5, triggers=1, foreign_keys=24, check_constraints=35, unique_indexes_not_pk=13, default_constraints=30, library_queries=16 |
| UI vs SQL | overview indicators | PASS | shown (63, 60583, 986, '2026-12-18'), SQL (63, 60583, 986, '2026-12-18') |
| UI vs SQL | latest close and volume of every catalogue row | PASS | 63 rows compared, 0 differ |
| export | complete CSV export equals the table | PASS | 60583 rows exported, 60583 in SQL, 0 differ |
| export | complete JSON export equals the table | PASS | 60583 rows exported, 60583 in SQL, 0 differ |
| export | complete XLSX export equals the table | PASS | 60583 rows exported, 60583 in SQL, 0 differ |
| UI vs SQL | row count of every table in Database Explorer | PASS | 22 tables |
| UI vs SQL | row count of every view in SQL Lab | PASS | 9 views |
| UI vs SQL | row count of every business query | PASS | W01=13 W02=63 W03=200 W04=33 W05=20 W06=184 W07=20 W08=7 W09=27 W10=3 W11=2 W12=22 W13=7 W14=24 W15=33 W16=48 |
| application | every read endpoint answers | PASS | 52 requests |
| data provenance | no synthetic or forecasting content in any response | PASS | 52 responses scanned |
| reconciliation | stock prices against DNSE, 2023-01-03 to 2026-12-18 | PASS | 63 symbols, 60583 provider bars, 60583 stored; missing 0, extra 0, price differences 0, volume differences 0 |
| reconciliation | index values against DNSE, 2023-01-03 to 2026-12-18 | PASS | 4 symbols, 3937 provider bars, 3937 stored; missing 0, extra 0, price differences 0, volume differences 0 |
