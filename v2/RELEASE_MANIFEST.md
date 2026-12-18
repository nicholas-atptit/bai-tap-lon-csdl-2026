# RELEASE_MANIFEST — danh sách tệp của bản V2 kèm SHA-256

* Nhánh: `improvement/marketlab-v2-database-hardening`; sinh từ cây làm việc dựa trên commit `7725433855f4`; commit gốc `main` = `c8f7c3924594` (không bị chạm).
* Danh sách gồm mọi tệp theo dõi + chưa theo dõi nhưng không bị bỏ qua dưới `v2/`, trừ chính tệp này; sinh bằng `scripts/build_release_manifest.py` (`--check` so sánh với tệp hiện có).
* Mã băm cho phép kiểm tra tệp đã nhận có đúng như đã phát hành; **không** chứng minh tác giả (không có chữ ký số).
* Tệp V1 ở thư mục gốc repo **không** thuộc danh sách vì không bị sửa (byte-identical với `main`; test `COMPAT-00`).

Tổng: **134** tệp.

## (gốc v2) — tệp gốc của v2 (4 tệp)

| Tệp | Byte | SHA-256 |
|---|---|---|
| `.gitignore` | 60 | `536c26bfab5e78a660db12129a8ed4b8eb0eaadd740dfe860f83b3a35d345074` |
| `CHANGELOG.md` | 2765 | `b4f1f911f3189df2bcd72b89abfc5bfebb57c6fdce879ba59f247dce11b4c9d3` |
| `README.md` | 4093 | `387f8ae8cea7cf3057f40c2842f54c28484261c30325955034873d20da7adcc2` |
| `START_HERE.md` | 3096 | `d9bbbdfd70014d590d3c121de478b5033ce818588646c92dbc727b7b22e25724` |

## data — dữ liệu MÔ PHỎNG (15 tệp)

| Tệp | Byte | SHA-256 |
|---|---|---|
| `data/sample/DailyPrice.csv` | 32251 | `3888a51cfb94ad7588e28fcaf88915ad8b0a2552b12cee763cda21be207191d3` |
| `data/sample/Dataset.csv` | 849 | `5d5acc1dbd755d943c3197418b02dd5bd5842d3a58e359f4a91020d05e44333e` |
| `data/sample/ForecastModel.csv` | 189 | `3a498c4cb8da2aa23b15b26ad38ca3fbb86f5dd6173f981010642763541e1cdd` |
| `data/sample/ForecastOrigin.csv` | 1660 | `f2cabdd805f9faadfbfa8c47b6667cc6b44e66f2fddf5576f68860a70de2c149` |
| `data/sample/ImportBatch.csv` | 497 | `6a98ec4a3cd2a166cf54376a93e0b745e32c71ae047699d0dc45f6a3fd8536d5` |
| `data/sample/IndexMembership.csv` | 1112 | `ba1ba9d4e6db89382be4ef1fbca2b0f489e9063c49f9a961025dc623d93f0631` |
| `data/sample/Industry.csv` | 264 | `2a7e75a9d8d8f679cea8b0a908a22d80d4d9f6b874874d921992d72ce35434d6` |
| `data/sample/Market.csv` | 83 | `86de389d4c6ac3a4569b5464c9c09c04d403ca40271aebbe0ffe1ab1682b0e86` |
| `data/sample/ModelRun.csv` | 627 | `e18cf2b364ef1f0e5d91464149ec547b62bda26cde7746eec67e6b3f911858d6` |
| `data/sample/Prediction.csv` | 11619 | `d1f0e3e2f02510191bdc2062eb67a21ec69cbc28d59913ddb8be6b8be2adf0ae` |
| `data/sample/Stock.csv` | 363 | `507969809dc709f03ef9b12f97ab9b1833c34daa8bd84d96e1ec319a78d92161` |
| `data/sample/StockIndex.csv` | 157 | `b3db5b57260b52f9ad49f52393801837b74e8ef6786fdd25b97906b314427cd7` |
| `data/sample/TargetDefinition.csv` | 132 | `6ddce6b3137ff1fcf0c725ec0e9b71e9f166dff7d797dfe965ac0fcd11deb5da` |
| `data/sample/TradingDay.csv` | 1658 | `59487eeead73dd913bb2f9ba459fee0daa589cde7caf4729ec15d6eb31b5f90d` |
| `data/sample/tables.json` | 194504 | `2281b6e09d89fd034d0647df4839d7736d863ecd90a591f3e852cf0bfe7a9310` |

## demo — kịch bản demo SSMS (10 tệp)

| Tệp | Byte | SHA-256 |
|---|---|---|
| `demo/00_preflight.sql` | 1574 | `df1c7a90cc4be24dfcdac3f474dd6b09231acceb1f15bc298e38a884c1c78fdd` |
| `demo/01_integrity.sql` | 3609 | `212b04cdf95ac898e41d92ba23079152c548840f810248473972033c9507b201` |
| `demo/02_pit_evaluation.sql` | 2344 | `af1feebacbbdb901bc5fb2f1cdd591a0ea1f1c07ae5098d2b8f472d7b0b74ff9` |
| `demo/03_import_ledger.sql` | 4642 | `dc27c01f7426992c422c8ef94220d5bfdc71d743cecdca638c662cf0482aceee` |
| `demo/04_transactions.sql` | 2565 | `0d78ad84282ccf067e7b385d5b8adbc9c0ffe2216fe1f73fe087c00b9da395c7` |
| `demo/04b_session_A.sql` | 1012 | `4856833b98f8bf16d2339a1aa70912e84e3c99925bdd6cf644eab860bd47a27e` |
| `demo/04c_session_B.sql` | 1270 | `0929449448f2ca38a1a738df14207fed734eede0ec3a4029492864c855f2356e` |
| `demo/05_security.sql` | 3765 | `f081ab01b576f856f96b89515e1d4cca932d3be0bac5681343ec33089ee1eb79` |
| `demo/06_sql_complexity.sql` | 3266 | `39c5d48e6e5438440d326c26ecca60134820505130dced58f41a1f2228a50dd8` |
| `demo/MASTER_DEMO.sql` | 18682 | `3086043cfe57bb09982ecdd26dd8d5531acfc298941cdb15aebcbd9294a95da1` |

## docs — tài liệu (28 tệp)

| Tệp | Byte | SHA-256 |
|---|---|---|
| `docs/BACKUP_RESTORE.md` | 2856 | `e92dd73b9b1db8f7d942a5d79458698dd04dcebe3fa6e821181f734cf8327c0a` |
| `docs/BASELINE_AUDIT.md` | 13944 | `092eb6eb446e0a8ac739f988c6dda3189db741dff25b4890cdb8fabc93eef17e` |
| `docs/DATA_DICTIONARY.md` | 15301 | `4e938041eb9d0145b9872f5482092eecc0c6c6bd1507b20268a1b76035abaed2` |
| `docs/DEFENSE_HANDBOOK.md` | 25768 | `dfde50419057bbc22d10f20406183de3021ec5dcec8a16f8977b82211dbd05a8` |
| `docs/DEMO_GUIDE.md` | 10853 | `fa933657963ef03ee687a785702daf12eefc4215538cb857472c37003df1ccf9` |
| `docs/ERROR_CODES.md` | 5778 | `9717fca640c98badb89a4a8e8aacb1652e9baed1267d71fa0822fc305937c081` |
| `docs/EVALUATION_DEFINITION.md` | 4527 | `d9d12432b4070a13278dfd79d9e3a92d0d5f693780510d71515497a4823a759f` |
| `docs/GATES.md` | 8453 | `e7d8168b7b4e70bb97de8a894f2e537393f1f0ac3a34ed8b90a94a20bab6773c` |
| `docs/INDEXING_PERFORMANCE.md` | 7110 | `833dc26febfffc5698e203d8037697dd5f19519cfa04123e47783210ea557b24` |
| `docs/LIMITATIONS.md` | 3874 | `c49a3157043f2ade31fe91f36debccca10ef62fcd2f5c019b1b641dafe738a75` |
| `docs/MIGRATION_GUIDE.md` | 3749 | `80aab99e65697081b302d94f4a1b17cc1787f3b878e7282116d2277e6327822b` |
| `docs/NORMALIZATION_DESIGN.md` | 9408 | `0d481842bd87389bda6a477806079f2530e8615193514dcd3efda206d7952c6e` |
| `docs/QUERY_HANDBOOK.md` | 80441 | `777c87904cb3bc2a71fd8d0413b77d04fdb42f4ace8337a3ec1283e1304cbe5c` |
| `docs/RESEARCH_INTEGRATION_MATRIX.md` | 9223 | `eba0b8d2a01e3a534ab535edc0ac19084499c2770b5e5553fd912b66ff1f5d0b` |
| `docs/SECURITY_GUIDE.md` | 6392 | `1538523dd0fceb50e1b147207d9201fd0488dfd193a52169cf168760e8af7358` |
| `docs/TESTING.md` | 4198 | `70d35976c085800d6f8a41af0726c830b0b94d141e640549778d74d6bd4105cd` |
| `docs/TRANSACTIONS_CONCURRENCY.md` | 9864 | `db4d81bf8e8466b9507a516cd57d0cdfdd2df6e8598e66df186227e2bf5220bf` |
| `docs/V1_COMPATIBILITY.md` | 2672 | `cd1e2914332b10fed5ff7a470e393b6739a148137bd5aa9e1237c0a89f751f68` |
| `docs/erd/PHYSICAL_SCHEMA.md` | 10640 | `d028f2a09aae27609b73acbdaec214592c2be5c4a264892ef4ffe638eb7a86cb` |
| `docs/erd/conceptual.mmd` | 1020 | `fa56f48fc6cc0c6c674d656e975c25dabe345081c99a929cc889cc3903fc0b85` |
| `docs/erd/conceptual_erd.pdf` | 38997 | `26ab29bfc6b2544505087553ce85619f1209a8d840769d8d3724fa8a2db61523` |
| `docs/erd/conceptual_erd.png` | 223348 | `88bcb1e8bd19b56087552eaae5b8d57f44e4859071abe437f8da9c079ed2e93e` |
| `docs/erd/conceptual_erd.svg` | 122117 | `67f328fdd2fc5bad51304f3cc5f8579d3d630550d7248fbc0abe91cfbfeacca3` |
| `docs/erd/logical.mmd` | 4847 | `5936a401867ec1c8fa6198b245a55f01220a42bb53aecbc12340b58b3e9ad3fb` |
| `docs/erd/metadata.json` | 30232 | `4c5a4d941cdc0cc52df497ae7fe48113ee97df1e57c23c3fffb5cf54af3aec98` |
| `docs/erd/physical_erd.pdf` | 72708 | `c61fdc0165eead175d8f6794c12b6ac14f59eb81bab343598453eef2c400ef85` |
| `docs/erd/physical_erd.png` | 622564 | `0e1a33afcc244794ccbcaafa12421995f1ba835f6bc54b4f8e9df972d2a8e222` |
| `docs/erd/physical_erd.svg` | 367559 | `028c9880530c2542b4cf2066567087da38f862b9937717527f5b21c46472dd9c` |

## evidence — bằng chứng (kết quả thật) (24 tệp)

| Tệp | Byte | SHA-256 |
|---|---|---|
| `evidence/backup_restore/result.json` | 1701 | `78ed02066479f56bb99ef899bd8efc8319cad88264f409ad971708daab2f33bd` |
| `evidence/benchmark/RESULTS.md` | 9702 | `d31581f11203b358a9f37aadbfc37ea3151677b9afa9c42d08e72db951cdd0ef` |
| `evidence/benchmark/results.json` | 98334 | `15abb9e28915606b7b37eeeefe18778328d3f1e594e11959ae3d26aeb6044f8f` |
| `evidence/final/SUMMARY.md` | 1858 | `d1d6f2a61b8e64af9bfad40274feac93260950a63cabc1d8e69f4a4f58305600` |
| `evidence/final/clone_repro.json` | 2693 | `711103fc40ed4cee7a97cb823f4a27009ed690d6a8e53e7e1293fc20490d7b2f` |
| `evidence/final/demo_outputs/00_preflight.txt` | 1097 | `d3a777dbe95bccaf4dfd03af75772937f81942ef84a3a7b16d2c31dd02939dac` |
| `evidence/final/demo_outputs/01_integrity.txt` | 1541 | `4f4da4e8e46d3065688bce792bde20cd816f1fa70b0147b3fb8ed5adfff4ce5a` |
| `evidence/final/demo_outputs/02_pit_evaluation.txt` | 2361 | `2ddc7ff32c338ca0f151ef7de2462d58bfeb451120e08f2c6a2315badea4b658` |
| `evidence/final/demo_outputs/03_import_ledger.txt` | 2059 | `0b39fbfe6070dd1f6950c9d0f2d9a42ce6415f4c08ae27d95dd0f545be0ef3ef` |
| `evidence/final/demo_outputs/03_import_ledger_rerun.txt` | 2243 | `4a461b8f7001e2be5f80546895612d7973146e674c4c02cf2536f76d4d2ed1a4` |
| `evidence/final/demo_outputs/04_transactions.txt` | 1022 | `a280dfa7e05b0ba7c44af488db6eed464dadd5c169f8cbba225b74ca68e3f31d` |
| `evidence/final/demo_outputs/04b_session_A.txt` | 119 | `143426ce464d1747b94f822d7842700275e55b99cd76bfe129a07db70a151537` |
| `evidence/final/demo_outputs/04c_session_B.txt` | 189 | `0ff915d9626bd2f6a6256672bc98a81e9a9fb1d69966ddac3cc170336a64728e` |
| `evidence/final/demo_outputs/05_security.txt` | 769 | `78547092e7092a3842b22272f5d02ea340732f813e600e695e8fdb0ab98b7cdb` |
| `evidence/final/demo_outputs/06_sql_complexity.txt` | 1706 | `eea945dc52ad13c4d2768a90b2c9723d32d80c40a26386d0b14bb4d68287f1fd` |
| `evidence/final/demo_outputs/MASTER_DEMO.txt` | 9128 | `21f12cc45a7dd78e5c205496ecb477b12ea3b3a75bd248b6cb69d52deef02787` |
| `evidence/final/deploy_main.log` | 1289 | `d7ce215a04e9e01f3e4f30591a31f7624f60f9b52e1c5aa1f644624085239488` |
| `evidence/final/migration_schema_diff.json` | 214 | `ae676fed919c554023cb3fa4633321e15bea607a5e3153494d8957cc2dd0da72` |
| `evidence/final/object_inventory.json` | 717 | `c177209f67f0c5f78061156100295b1c0b9bef0f712857474c65b503ef6f034e` |
| `evidence/final/query_outputs.json` | 23501 | `effda27876f82cef01bbfb9d12d0a471c28d10518cd6647b8f5b43a47f0b2c69` |
| `evidence/final/results.json` | 180310 | `748659408bd2814d87e703eb3b76a7a547a6dfe9886ec6166673d13086d2559b` |
| `evidence/final/summary.txt` | 33876 | `0136b34578efeda2d03b3821b4a6deae1538fbe97704a21602166a8316e2f8b8` |
| `evidence/final/v1_queries_on_v2.log` | 11389 | `5473cc587fa4ab941cbd3b9dc7aa7da443c5746da4c1a5522350756d7f4c6531` |
| `evidence/final/v1_tests_on_v2.log` | 5080 | `65704843bf472d49c0eb44d6d0608ca900837a315d6d658799d5683eca4b6373` |

## migrations — V1 → V2 (4 tệp)

| Tệp | Byte | SHA-256 |
|---|---|---|
| `migrations/V1_to_V2.head.sql` | 4317 | `ca4bdc6311b33df4e6339fd59dd0fcbf1d936eed1fb72c0813455d78c5ca7afd` |
| `migrations/V1_to_V2.sql` | 72474 | `3a10a382787c144d7e47bbebe336beb3ed3058bc527cb49a34b1b7532e9cd354` |
| `migrations/V1_to_V2.stepA2.sql` | 1347 | `f03560901bebdb8decc7b5e17fa28926aa9f21caebf77c9d6cfd112a31266502` |
| `migrations/V1_to_V2.tail.sql` | 920 | `8a300f1247569cebea9a6e53515a65366709944baa9c7cdca15b67ab5e240e3f` |

## queries — ngân hàng truy vấn (2 tệp)

| Tệp | Byte | SHA-256 |
|---|---|---|
| `queries/query_bank_sql.py` | 23156 | `0eba7b64142fed2745f90ab5d7559fe5d85ec41a964fa9ddf04d4725f79d833c` |
| `queries/query_notes.py` | 28897 | `692974f5c43dcb7170775d5668b512952d878cafdaf1c0ff3b9d178737ba4fbe` |

## report — báo cáo học thuật (3 tệp)

| Tệp | Byte | SHA-256 |
|---|---|---|
| `report/BAO_CAO.md` | 35471 | `1f230cffd1c37e3d1feb82fa8b3f704e709bfce413410d3def8d4b09585772d9` |
| `report/BAO_CAO_MarketLab_V2.docx` | 848823 | `e7108d381bcfa10966908afc9b326fcc05940a59ff9f20d33fbe8571a088fda6` |
| `report/BAO_CAO_MarketLab_V2.pdf` | 934361 | `f9baec71f1ca4f8d4a6fd15e429ddf95f18d4e10c334f328cdda54ecfe0a28b2` |

## scripts — bộ sinh/benchmark/kiểm tra (16 tệp)

| Tệp | Byte | SHA-256 |
|---|---|---|
| `scripts/backup_restore_demo.py` | 5603 | `d9f58636447ae525809cdb2b010644f16ab72865e369027995db1599c9021125` |
| `scripts/benchmark.py` | 15894 | `9526d90c06551f2f3d216853be47187faaedccac4c06a415510a286d34bb8ae4` |
| `scripts/build_data_dictionary.py` | 6366 | `c9c333cade113a02ca9484f604146f4555745a9e66982f6fd82a249c8a6f81bc` |
| `scripts/build_erd.py` | 18982 | `3b0304b5811652b6fffc1e7a38c9cf631b2ed08461e43f07c9da488bb168dbfd` |
| `scripts/build_final_evidence.py` | 4287 | `a7cdf88e76a78a164e39d5a0a573a40ab82a2af1841d707aaf8b99a63023da9d` |
| `scripts/build_master_demo.py` | 2240 | `6112884f82af0cb53d97e06d417463af91028792f0004af8f08d01fe701532ab` |
| `scripts/build_queries.py` | 2216 | `bc9de061ed16e5195acde5c6a0eae48d4cb6e89c97fce3b5f4e6b289d0b6f461` |
| `scripts/build_query_handbook.py` | 4382 | `dbc5b2a3aa713df44f6b0c5486f6915f97187ce07305a7e931e3cbc29749a3f2` |
| `scripts/build_release_manifest.py` | 3524 | `aa4ecfaffbbc1d65cf07329610d15db8a88eac2f4312df69be4e8b54743855b2` |
| `scripts/build_report.py` | 32766 | `5ab506deb7c58ecf2bdca2e5e875394b5416c5df0a3c32bf7db23be1f486cc78` |
| `scripts/build_slides.py` | 20797 | `4f4487af1335f48df56aa0abc2a5d1102f23c3f44c66a6a25bd6600fad6b8b13` |
| `scripts/build_v2.py` | 17042 | `8a89d1b45118ea1e5787af87fa64300b8c7aef4cf1a84e4188d3afbfec642654` |
| `scripts/check_v2_publication.py` | 5414 | `e1bafc4f3b606fe6c9a82bcd2e5f2c45681d1e826cffc1faba9e35c2480e527e` |
| `scripts/clone_repro.py` | 4222 | `2b93c9df3479c0df55aa5dfd3c210c78dd58d4bf2eec0980827aa3dd6733fa92` |
| `scripts/deploy_scratch.ps1` | 1509 | `6b5f201ea1f30a4bbd1072621c6b705f48066ccfff0660b5e5ec6355f7ca6a1a` |
| `scripts/object_inventory.py` | 2691 | `e9dc0a60c14f9cf4498025fefc5ad3b13a8866cdd55b8834297fd35e559b0187` |

## slides — bài trình bày (2 tệp)

| Tệp | Byte | SHA-256 |
|---|---|---|
| `slides/TRINH_BAY_MarketLab_V2.pdf` | 881585 | `86b81e2877583be44171a17b47143641ec310f25e297835fb031d7599351312d` |
| `slides/TRINH_BAY_MarketLab_V2.pptx` | 718394 | `9fd513234f948c467d4e91103214dbd303f148761acb9c004e9e2b8a419d108f` |

## sql — SQL triển khai (đánh số, + all_in_one.sql sinh tự động) (12 tệp)

| Tệp | Byte | SHA-256 |
|---|---|---|
| `sql/00_create_database.sql` | 1793 | `f987b07f55b9a94065328f020e9dc1d32df4707a7df5c7374b0a336009fd250c` |
| `sql/01_create_tables.sql` | 13984 | `735562df17c6990d753b0528714d9c885a70329e36f34a11d37942eb79910cd7` |
| `sql/02_constraints_indexes.sql` | 12306 | `0cd55d340db71f82596f536873166282caf2a8643f612cd80fa138dffcdb278e` |
| `sql/03_insert_sample_data.sql` | 137549 | `b20cc4c580894f3c895f3aca758d6eec17d6b278152bc4a9ab45db3e41e785b9` |
| `sql/04_functions.sql` | 6725 | `bce3ea518b602a42970c1025d16fe01ca30e78d013c7883edcef8db1244f99cf` |
| `sql/05_views.sql` | 5499 | `0b0d17638480b6a74a28323351a131df638d395fd3b0cac978782d8b5b1b3c01` |
| `sql/06_stored_procedures.sql` | 22655 | `036b4a3658715fe42cf623c7657bdcca0093831a01c6c639acf6a37a2e922c23` |
| `sql/07_business_queries.sql` | 13491 | `678737476678dd8815836278322340a706fab258c3ee2adbd4b5c17e7c21be75` |
| `sql/07_security.sql` | 3237 | `85643c497de7434a5ba3b0fe69875b360d9d3478bf6ff3bfb1ecf064fed868e3` |
| `sql/07b_advanced_queries.sql` | 8537 | `8a9d56807fb2f7e32d24c475cc559262da84223636f4da6f85874a64f045e56b` |
| `sql/08_finalize.sql` | 796 | `5c80407fb9be3cb036f8b93eda109314c8aeb2cc0130d05f2fe1e0aaa603ba6b` |
| `sql/all_in_one.sql` | 204831 | `1add8c470f7a698b7188a58e98eaa2130f118deb314ac4980bc617f3c96f9394` |

## tests — bộ kiểm thử (14 tệp)

| Tệp | Byte | SHA-256 |
|---|---|---|
| `tests/common.py` | 8686 | `acc2b98420b5833c4ad447a58ec25420b70cb60b1d353129b429b81b3e5494f6` |
| `tests/independent_eval.py` | 4232 | `d9ea98cb18ab16690ae7ccfceaf2bfac92f292ab32200a7022df4b3831d8668d` |
| `tests/run_suite.py` | 2788 | `13af1eccc6282cec58cf9edd89d3e9a34f63afd21c9821ab17e52bf51373df12` |
| `tests/t_conc.py` | 20361 | `565d4bc75cae57daa9dd8deea28ed7e06edb15a8ca0caf51db2aa001a03bc1dd` |
| `tests/t_demo.py` | 10535 | `503def5755edb84d500fae152b00db17bd80581c197f90843af5553041a316cf` |
| `tests/t_docs.py` | 6493 | `d4b54badec13d5c3ea9f59866ef8249dd4dd5228eaba41207248a1fe8000fe9a` |
| `tests/t_eval.py` | 16996 | `85d73671fc958e439e207a4a910650e0958f3b74d170b0637fa60e2473da125c` |
| `tests/t_import.py` | 13620 | `2f5a2c8180e0f227f8607dde84791940d537582c9de8b3123ad98f73ed0a0e99` |
| `tests/t_integrity.py` | 18919 | `870b6a96a0f109d83e4f185d9c26b77ca2298e5dd95711fe9d8368926c6428cf` |
| `tests/t_legacy_v1.py` | 4247 | `564cd46fdedb75a8f65c5d0f104bfb5650e4de2ab1901e8dbc4ccc1ddd2b0fb5` |
| `tests/t_migration.py` | 14020 | `936258fcd7a4cdcbe80866f1721f5db753e6d5d298857c1111e1965e47a95872` |
| `tests/t_proc.py` | 16123 | `d548a44947cfd2254e5929693531cfd7bd8ef4a46d996e533c4e98d3eeca83b1` |
| `tests/t_queries.py` | 18948 | `3513d8254be6d89c66396a74b4973dbf35552cfea0742671cf27c222f0588010` |
| `tests/t_security.py` | 9328 | `9795397b967db29ae292bdc330da788377f535a8de7de991a680aabd605fc664` |
