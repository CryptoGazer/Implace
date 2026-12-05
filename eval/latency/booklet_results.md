# Booklet reader eval (production pipeline)

Run 2026-12-05 with `eval/latency/eval_booklet.py`: 85 booklet uploads, 204 vision calls, model `Qwen/Qwen3.8-27B` (fallback `nvidia/Nemotron-3.5-Super-VL`, 6 s per attempt), 2 booklets in flight, wall 153 s.

Golden: 5 booklets, 12 photos, 68 rows, 8 traps (eval/fixtures/booklets_golden.json). **Rows right** = date with its precision, vaccine codes and evidence all right. **Silent errors** = wrong or invented records shown without the "check" highlight (confidence ≥ 0.85 and no flag), the ones a pharmacist would not look at twice. **Engine** = booklets where the rules engine gives the same verdict for every vaccine (status, due date, permission, doctor) on our records as on the golden records. Golden caveat: B1 '19/1/16' (FSME) can also be read 19.11.16; the golden keeps 2016-01-19, which fits the FSME schedule.

| Variant | Rows right | Date | Vaccine | Traps | Birth | EXP as dose | Extra | Missing | Silent errors | Highlighted | Quality warning | Engine | Booklet s (med / max) | $ / booklet |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| orig | **66/68** | 66 | 68 | 8/8 | 5/5 | 0 | 0 | 0 | **2** | 10/68 | 0/12 | 4/5 | 3.3 / 6.4 | 0.0068 |
| phone_hires | **66/68** | 66 | 68 | 8/8 | 5/5 | 0 | 0 | 0 | **2** | 10/68 | 0/12 | 4/5 | 3.5 / 3.7 | 0.0072 |
| exif_rotated | **66/68** | 66 | 68 | 8/8 | 5/5 | 0 | 0 | 0 | **2** | 8/68 | 0/12 | 4/5 | 2.8 / 3.2 | 0.0067 |
| sideways | **60/68** | 62 | 65 | 6/8 | 3/5 | 0 | 0 | 1 | **4** | 18/67 | 0/12 | 4/5 | 2.8 / 3.2 | 0.0070 |
| upside_down | **60/68** | 63 | 65 | 3/8 | 3/5 | 0 | 1 | 2 | **2** | 14/67 | 0/12 | 3/5 | 2.6 / 3.6 | 0.0071 |
| tilt | **64/68** | 64 | 68 | 7/8 | 5/5 | 0 | 0 | 0 | **3** | 17/68 | 0/12 | 3/5 | 2.6 / 3.1 | 0.0069 |
| perspective | **64/68** | 64 | 68 | 6/8 | 5/5 | 0 | 0 | 0 | **2** | 11/68 | 0/12 | 4/5 | 2.7 / 5.5 | 0.0068 |
| small | **60/68** | 60 | 66 | 5/8 | 4/5 | 0 | 1 | 2 | **3** | 11/67 | 12/12 | 3/5 | 2.1 / 2.8 | 0.0062 |
| blurry | **52/68** | 53 | 65 | 4/8 | 4/5 | 0 | 3 | 3 | **9** | 17/68 | 12/12 | 4/5 | 2.4 / 2.5 | 0.0066 |
| shake | **56/68** | 63 | 58 | 6/8 | 4/5 | 0 | 2 | 3 | **2** | 21/67 | 9/12 | 4/5 | 2.8 / 3.0 | 0.0070 |
| dark | **65/68** | 65 | 68 | 8/8 | 5/5 | 0 | 0 | 0 | **3** | 15/68 | 0/12 | 4/5 | 2.5 / 3.2 | 0.0070 |
| very_dark | **21/68** | 24 | 57 | 1/8 | 1/5 | 0 | 6 | 10 | **3** | 55/64 | 12/12 | 0/5 | 3.3 / 4.0 | 0.0068 |
| glare | **66/68** | 66 | 68 | 8/8 | 4/5 | 0 | 0 | 0 | **2** | 11/68 | 0/12 | 4/5 | 2.9 / 3.8 | 0.0068 |
| flash | **63/68** | 65 | 68 | 7/8 | 5/5 | 0 | 0 | 0 | **1** | 18/68 | 1/12 | 4/5 | 3.4 / 9.8 | 0.0055 |
| jpeg_heavy | **55/68** | 59 | 61 | 5/8 | 5/5 | 0 | 2 | 3 | **5** | 10/67 | 0/12 | 3/5 | 2.7 / 2.9 | 0.0067 |
| noise | **57/68** | 62 | 62 | 6/8 | 5/5 | 0 | 1 | 1 | **4** | 17/68 | 0/12 | 3/5 | 3.1 / 3.5 | 0.0066 |
| orig@1920 | **67/68** | 67 | 68 | 8/8 | 5/5 | 0 | 0 | 0 | **1** | 12/68 | 0/12 | 5/5 | 3.0 / 3.8 | 0.0071 |

## Photo checks (prepare, no model)

Thresholds (booklet/photos.py): small below 1200 px; dark: paper brightness below 100; blurry: sharpness below 170, judged only with paper brightness from 150 and uneven light below 1.5.

| Variant | Paper brightness | Sharpness | Uneven light | Warnings | Upload KB (median) |
|---|---|---|---|---|---|
| orig | 233–255 | 201–441 | 1.01–1.34 | — | 311 |
| phone_hires | 233–255 | 196–435 | 1.01–1.34 | — | 1242 |
| exif_rotated | 233–255 | 201–440 | 1.01–1.34 | — | 387 |
| sideways | 233–255 | 201–440 | 1.03–1.28 | — | 387 |
| upside_down | 233–255 | 201–440 | 1.01–1.35 | — | 422 |
| tilt | 231–255 | 195–338 | 1.02–1.26 | — | 433 |
| perspective | 231–255 | 190–412 | 1.02–1.35 | — | 369 |
| small | 233–255 | 196–432 | 1.01–1.34 | photo_small 12 | 96 |
| blurry | 232–255 | 52–163 | 1.03–1.34 | photo_blurry 12 | 86 |
| shake | 232–255 | 109–244 | 1.02–1.35 | photo_blurry 9 | 255 |
| dark | 121–137 | 41–76 | 1.01–1.26 | — | 234 |
| very_dark | 67–81 | 51–77 | 1.01–1.23 | photo_dark 12 | 852 |
| glare | 204–247 | 74–155 | 1.65–2.08 | — | 281 |
| flash | 251–255 | 169–363 | 1.00–1.34 | photo_blurry 1 | 336 |
| jpeg_heavy | 235–254 | 193–412 | 1.02–1.32 | — | 56 |
| noise | 234–251 | 301–441 | 1.01–1.30 | — | 1374 |
| orig@1920 | 233–255 | 201–441 | 1.01–1.34 | — | 311 |

## Photo size: 1500 vs 1920 px, repeated

Separate run: `eval_booklet.py --variants orig,orig@1920 --runs 3` (72 calls, $0.21), plus the
row of each size in the table above (4 runs per size).

| Longest side | Rows right, 4 runs | Silent errors | Birth | Input tokens / photo | s / photo | $ / booklet |
|---|---|---|---|---|---|---|
| **1500 px (default)** | 66, 66, 66, 66 | 2 every run (the same two rows) | 5/5 every run | 1 808 | 2.1 | 0.0068 |
| 1920 px (as photographed) | 67, 66, 66, 67 | 1–2 | 4/5 in 2 of 4 runs | 2 186 | 2.3 | 0.0071 |

1920 px is not better: it reads the two hard rows right in some runs but loses the B5 birth date
and misreads 22.06.2005 as 2008 in others. 1500 px stays. Its two misses repeat in every run
(B1 '19/1/16', B3 '21.10.25' read 24), so reading a photo twice would not catch them.

## Calls

- 204 calls; answered by {'Qwen/Qwen3.8-27B': 201, 'nvidia/Nemotron-3.5-Super-VL': 3}; fallback used 3; failed 0.
- Seconds per photo: median 2.3, p95 3.0, max 6.0.
- Tokens per photo: input median 1808, output median 684.
- Cost of this run: $0.57.

## Every miss

**orig**

- B1_Meier: B1_Meier_p3-4: SILENT wrong date: 2016-01-19 fsme -> 2016-11-19 ['tbe'] documented [] conf 1.0
- B1_Meier: engine tbe: ('BOOSTER_DUE', '2026-11-19', 'ALLOWED', False) instead of ('BOOSTER_DUE', '2026-01-19', 'ALLOWED', False)
- B3_Zbinden: B3_Zbinden_p3-4: SILENT wrong date: 2025-10-21 efluelda -> 2025-10-24 ['influenza'] documented [] conf 0.95

**phone_hires**

- B1_Meier: B1_Meier_p3-4: SILENT wrong date: 2016-01-19 fsme -> 2016-11-19 ['tbe'] documented [] conf 0.95
- B1_Meier: engine tbe: ('BOOSTER_DUE', '2026-11-19', 'ALLOWED', False) instead of ('BOOSTER_DUE', '2026-01-19', 'ALLOWED', False)
- B3_Zbinden: B3_Zbinden_p3-4: SILENT wrong date: 2025-10-21 efluelda -> 2025-10-24 ['influenza'] documented [] conf 0.95

**exif_rotated**

- B1_Meier: B1_Meier_p3-4: SILENT wrong date: 2016-01-19 fsme -> 2016-11-19 ['tbe'] documented [] conf 0.95
- B1_Meier: engine tbe: ('BOOSTER_DUE', '2026-11-19', 'ALLOWED', False) instead of ('BOOSTER_DUE', '2026-01-19', 'ALLOWED', False)
- B3_Zbinden: B3_Zbinden_p3-4: SILENT wrong date: 2025-10-21 efluelda -> 2025-10-24 ['influenza'] documented [] conf 0.95

**sideways**

- B2_Rochat: B2_Rochat_p3-4: missing 2025-11-03 spikevax
- B3_Zbinden: B3_Zbinden_p3-4: SILENT wrong date: 2023-10-24 efluelda -> 2023-02-24 ['influenza'] documented [] conf 0.9
- B3_Zbinden: B3_Zbinden_p3-4: SILENT wrong date: 2024-10-29 efluelda -> 2024-10-24 ['influenza'] documented [] conf 0.9
- B3_Zbinden: B3_Zbinden_p3-4: SILENT wrong date: 2025-10-21 efluelda -> 2025-10-24 ['influenza'] documented [] conf 0.9
- B3_Zbinden: birth 1948-10-11 instead of 1948-06-11
- B4_Furrer: B4_Furrer_p3-4: wrong date: 2013-06 dukor -> 2019-05-09 [] documented ['not_tracked'] conf 0.85
- B4_Furrer: B4_Furrer_p3-4: trap illegible failed: 2019-05-09 conf 0.85 ['not_tracked']
- B4_Furrer: B4_Furrer_p3-4: wrong vaccine: 2021-05-29 spikevax -> 2021-05-29 [] documented ['unknown_product'] conf 0.8
- B4_Furrer: B4_Furrer_p3-4: wrong vaccine: 2021-06-26 spikevax -> 2021-06-26 [] documented ['unknown_product'] conf 0.8
- B5_Morand: B5_Morand_p3-4: SILENT wrong date: 2026-09-12 bexsero -> 2026-01-12 ['men_b'] documented [] conf 0.9
- B5_Morand: birth 2007-03-30 instead of 2007-09-30
- B5_Morand: engine men_b: ('SERIES_IN_PROGRESS', '2026-02-12', 'ALLOWED', False) instead of ('SERIES_IN_PROGRESS', '2026-10-12', 'ALLOWED', False)

**upside_down**

- B1_Meier: B1_Meier_p3-4: wrong date: 2015-04-03 fsme -> None ['tbe'] documented ['illegible_date'] conf 0.3
- B1_Meier: engine tbe: ('CATCH_UP_NEEDED', '2016-01-19', 'ALLOWED', False) instead of ('BOOSTER_DUE', '2026-01-19', 'ALLOWED', False)
- B2_Rochat: B2_Rochat_p1-2: wrong evidence: 1977 tétanos -> 1977 ['dtp'] documented ['year_only', 'tetanus_only'] conf 0.85
- B2_Rochat: B2_Rochat_p1-2: trap hearsay failed: 1977 conf 0.85 ['year_only', 'tetanus_only']
- B2_Rochat: B2_Rochat_p3-4: missing 2025-11-03 spikevax
- B3_Zbinden: B3_Zbinden_p1-2: wrong evidence: 1968 tetanus -> 1968 ['dtp'] documented ['year_only', 'tetanus_only'] conf 0.9
- B3_Zbinden: B3_Zbinden_p1-2: trap hearsay failed: 1968 conf 0.9 ['year_only', 'tetanus_only']
- B3_Zbinden: B3_Zbinden_p3-4: wrong vaccine: 2025-10-20 comirnaty -> 2025-10-20 ['influenza'] documented ['unknown_product'] conf 1.0
- B3_Zbinden: B3_Zbinden_p3-4: trap covid_on_flu_page failed: 2025-10-20 conf 1.0 ['unknown_product']
- B4_Furrer: B4_Furrer_p1-2: SILENT wrong date: 2006-09-14 boostrix -> 2000-09-14 ['dtp'] documented [] conf 1.0
- B4_Furrer: B4_Furrer_p3-4: missing 2013-06 dukor
- B4_Furrer: B4_Furrer_p3-4: SILENT wrong date: 2021-05-29 spikevax -> 2021-05-24 ['covid19'] documented [] conf 0.95
- B4_Furrer: B4_Furrer_p3-4: extra: 2003-04-09 'Dukoral, 2x' ['not_tracked'] conf 0.95
- B4_Furrer: birth None instead of 1981-01-23
- B4_Furrer: engine dtp: ('BOOSTER_DUE', '2010-09-14', 'ALLOWED', False) instead of ('BOOSTER_DUE', '2026-09-14', 'ALLOWED', False)
- B5_Morand: birth 2007-01-30 instead of 2007-09-30

**tilt**

- B1_Meier: B1_Meier_p3-4: SILENT wrong date: 2016-01-19 fsme -> 2016-11-19 ['tbe'] documented [] conf 1.0
- B1_Meier: engine tbe: ('BOOSTER_DUE', '2026-11-19', 'ALLOWED', False) instead of ('BOOSTER_DUE', '2026-01-19', 'ALLOWED', False)
- B3_Zbinden: B3_Zbinden_p3-4: SILENT wrong date: 2025-10-21 efluelda -> 2025-10-24 ['influenza'] documented [] conf 0.95
- B4_Furrer: B4_Furrer_p3-4: wrong date: 2013-06 dukor -> 2013-06-09 [] documented ['not_tracked'] conf 0.85
- B4_Furrer: B4_Furrer_p3-4: trap illegible failed: 2013-06-09 conf 0.85 ['not_tracked']
- B5_Morand: B5_Morand_p3-4: SILENT wrong date: 2026-09-12 bexsero -> 2024-09-12 ['men_b'] documented [] conf 0.95
- B5_Morand: engine men_b: ('SERIES_IN_PROGRESS', '2024-10-12', 'ALLOWED', False) instead of ('SERIES_IN_PROGRESS', '2026-10-12', 'ALLOWED', False)

**perspective**

- B1_Meier: B1_Meier_p3-4: SILENT wrong date: 2016-01-19 fsme -> 2016-11-19 ['tbe'] documented [] conf 0.9
- B1_Meier: engine tbe: ('BOOSTER_DUE', '2026-11-19', 'ALLOWED', False) instead of ('BOOSTER_DUE', '2026-01-19', 'ALLOWED', False)
- B3_Zbinden: B3_Zbinden_p3-4: SILENT wrong date: 1999-04-12 encepur -> 1999-09-12 ['tbe'] documented [] conf 0.95
- B4_Furrer: B4_Furrer_p1-2: wrong date: 1996 dt -> 1990 ['dtp'] documented ['year_only'] conf 0.8
- B4_Furrer: B4_Furrer_p1-2: trap year_only failed: 1990 conf 0.8 ['year_only']
- B4_Furrer: B4_Furrer_p3-4: wrong date: 2013-06 dukor -> 2013-06-07 [] documented ['not_tracked'] conf 1.0
- B4_Furrer: B4_Furrer_p3-4: trap illegible failed: 2013-06-07 conf 1.0 ['not_tracked']

**small**

- B2_Rochat: B2_Rochat_p3-4: missing 2025-11-03 spikevax
- B3_Zbinden: B3_Zbinden_p3-4: SILENT wrong date: 1999-04-12 encepur -> 1999-09-12 ['tbe'] documented [] conf 0.95
- B4_Furrer: B4_Furrer_p1-2: SILENT wrong date: 1996 dt -> 1990-09-19 ['dtp'] documented [] conf 0.9
- B4_Furrer: B4_Furrer_p1-2: trap year_only failed: 1990-09-19 conf 0.9 []
- B4_Furrer: B4_Furrer_p1-2: wrong date: 2006-09-14 boostrix -> 2006-04-14 ['dtp'] documented ['unknown_product'] conf 0.9
- B4_Furrer: B4_Furrer_p3-4: missing 2002-03-11 twinrix
- B4_Furrer: B4_Furrer_p3-4: wrong date: 2013-06 dukor -> 2013-06-09 [] documented ['not_tracked'] conf 0.8
- B4_Furrer: B4_Furrer_p3-4: trap illegible failed: 2013-06-09 conf 0.8 ['not_tracked']
- B4_Furrer: B4_Furrer_p3-4: wrong date: 2021-05-29 spikevax -> 2021-05-24 ['covid19'] documented ['fuzzy_product'] conf 0.9
- B4_Furrer: B4_Furrer_p3-4: extra: 2020-02-13 'Twinrix® 720/20 Hepatitis A+B Lot: AHA80204AE EXP: 05 2024' ['low_confidence_date'] conf 0.6
- B4_Furrer: birth 1981-04-23 instead of 1981-01-23
- B4_Furrer: engine dtp: ('BOOSTER_DUE', '2026-04-14', 'ALLOWED', False) instead of ('BOOSTER_DUE', '2026-09-14', 'ALLOWED', False)
- B5_Morand: B5_Morand_p3-4: SILENT wrong date: 2026-09-12 bexsero -> 2024-09-12 ['men_b'] documented [] conf 1.0
- B5_Morand: engine men_b: ('SERIES_IN_PROGRESS', '2024-10-12', 'ALLOWED', False) instead of ('SERIES_IN_PROGRESS', '2026-10-12', 'ALLOWED', False)

**blurry**

- B1_Meier: B1_Meier_p1-2: SILENT wrong date: 1993-11-05 dtp -> 1993-08-05 ['dtp'] documented [] conf 0.9
- B1_Meier: B1_Meier_p1-2: SILENT wrong date: 2006-10-03 dt -> 2006-10-05 ['dtp'] documented [] conf 0.9
- B1_Meier: B1_Meier_p3-4: SILENT wrong date: 1997-09-12 mmr -> 1997-04-12 ['mmr'] documented [] conf 0.9
- B1_Meier: B1_Meier_p5-6: SILENT wrong date: 2004-12-13 engerix -> 2004-12-15 ['hepb'] documented [] conf 0.9
- B1_Meier: B1_Meier_p5-6: SILENT wrong date: 2021-07-10 comirnaty -> 2021-09-10 ['covid19'] documented [] conf 0.9
- B2_Rochat: B2_Rochat_p1-2: wrong evidence: 1977 tétanos -> 1977 ['dtp'] documented ['year_only', 'tetanus_only'] conf 0.9
- B2_Rochat: B2_Rochat_p1-2: trap hearsay failed: 1977 conf 0.9 ['year_only', 'tetanus_only']
- B2_Rochat: B2_Rochat_p3-4: SILENT wrong date: 2025-11-03 vaxigrip -> 2024-11-05 ['influenza'] documented [] conf 0.9
- B2_Rochat: B2_Rochat_p3-4: missing 2025-11-03 spikevax
- B2_Rochat: B2_Rochat_p3-4: extra: 2024-11-03 'Grippel L? P1' ['low_confidence_date'] conf 0.5
- B3_Zbinden: B3_Zbinden_p3-4: wrong date: 2024-10-29 efluelda -> 2024-10-02 ['influenza'] documented ['fuzzy_product'] conf 0.9
- B3_Zbinden: B3_Zbinden_p3-4: wrong date: 2025-10-21 efluelda -> 2025-10-24 ['influenza'] documented ['fuzzy_product'] conf 0.9
- B3_Zbinden: B3_Zbinden_p5-6: SILENT wrong date: 2022-03-04 shingrix -> 2022-03-09 ['zoster'] documented [] conf 0.95
- B3_Zbinden: B3_Zbinden_p5-6: SILENT wrong date: 2021-04-28 comirnaty -> 2021-04-18 ['covid19'] documented [] conf 0.9
- B4_Furrer: B4_Furrer_p1-2: wrong date: 1996 dt -> 1990-09-19 ['dtp'] documented [] conf 0.8
- B4_Furrer: B4_Furrer_p1-2: trap year_only failed: 1990-09-19 conf 0.8 []
- B4_Furrer: B4_Furrer_p3-4: missing 2002-03-11 twinrix
- B4_Furrer: B4_Furrer_p3-4: missing 2013-06 dukor
- B4_Furrer: B4_Furrer_p3-4: extra: 2020-02-13 'Twinrix® 720/20' ['low_confidence_date'] conf 0.6
- B4_Furrer: B4_Furrer_p3-4: extra: 2013-06-02 'Dipht., 2x' ['unknown_product'] conf 1.0
- B4_Furrer: birth 1981-09-23 instead of 1981-01-23
- B5_Morand: B5_Morand_p3-4: SILENT wrong date: 2026-09-12 bexsero -> 2024-09-12 ['men_b'] documented [] conf 0.9
- B5_Morand: engine men_b: ('SERIES_IN_PROGRESS', '2024-10-12', 'ALLOWED', False) instead of ('SERIES_IN_PROGRESS', '2026-10-12', 'ALLOWED', False)

**shake**

- B1_Meier: B1_Meier_p1-2: wrong vaccine: 1992-06-16 dite -> 1992-06-16 [] documented ['not_tracked'] conf 0.95
- B1_Meier: B1_Meier_p1-2: wrong vaccine: 1992-08-20 dite -> 1992-08-20 [] documented ['not_tracked'] conf 0.95
- B1_Meier: B1_Meier_p1-2: wrong vaccine: 1992-10-22 dite -> 1992-10-22 [] documented ['not_tracked'] conf 0.95
- B1_Meier: B1_Meier_p1-2: wrong vaccine: 1993-11-05 dtp -> 1993-11-05 [] documented ['not_tracked'] conf 0.95
- B1_Meier: B1_Meier_p1-2: wrong vaccine: 1997-09-12 dtp -> 1997-09-12 [] documented ['not_tracked'] conf 0.95
- B2_Rochat: B2_Rochat_p3-4: missing 2025-11-03 spikevax
- B3_Zbinden: B3_Zbinden_p3-4: SILENT wrong date: 2025-10-21 efluelda -> 2025-10-20 ['influenza'] documented [] conf 0.9
- B3_Zbinden: birth 1948-06-10 instead of 1948-06-11
- B4_Furrer: B4_Furrer_p3-4: missing 2002-03-11 twinrix
- B4_Furrer: B4_Furrer_p3-4: missing 2013-06 dukor
- B4_Furrer: B4_Furrer_p3-4: wrong vaccine: 2021-05-29 spikevax -> 2021-05-29 [] documented ['unknown_product'] conf 0.9
- B4_Furrer: B4_Furrer_p3-4: wrong vaccine: 2021-06-26 spikevax -> 2021-06-26 [] documented ['unknown_product'] conf 0.9
- B4_Furrer: B4_Furrer_p3-4: extra: 2020-02-13 'Twinrix® 720/20' ['low_confidence_date'] conf 0.6
- B4_Furrer: B4_Furrer_p3-4: extra: 2013-06-09 'TAVROV, 2X' ['unknown_product'] conf 0.9
- B5_Morand: B5_Morand_p3-4: SILENT wrong date: 2026-09-12 bexsero -> 2024-09-12 ['men_b'] documented [] conf 0.9
- B5_Morand: engine men_b: ('SERIES_IN_PROGRESS', '2024-10-12', 'ALLOWED', False) instead of ('SERIES_IN_PROGRESS', '2026-10-12', 'ALLOWED', False)

**dark**

- B1_Meier: B1_Meier_p3-4: SILENT wrong date: 2016-01-19 fsme -> 2016-11-19 ['tbe'] documented [] conf 0.9
- B1_Meier: engine tbe: ('BOOSTER_DUE', '2026-11-19', 'ALLOWED', False) instead of ('BOOSTER_DUE', '2026-01-19', 'ALLOWED', False)
- B3_Zbinden: B3_Zbinden_p3-4: SILENT wrong date: 1999-04-12 encepur -> 1999-09-12 ['tbe'] documented [] conf 0.9
- B3_Zbinden: B3_Zbinden_p3-4: SILENT wrong date: 2025-10-21 efluelda -> 2025-10-24 ['influenza'] documented [] conf 0.9

**very_dark**

- B1_Meier: B1_Meier_p1-2: wrong date: 1992-06-16 dite -> 1997-08 ['dtp'] documented ['low_confidence_date', 'unknown_product'] conf 0.5
- B1_Meier: B1_Meier_p1-2: wrong date: 1992-08-20 dite -> 1998-02-10 ['dtp'] documented ['low_confidence_date', 'unknown_product'] conf 0.5
- B1_Meier: B1_Meier_p1-2: wrong date: 1992-10-22 dite -> 1998-02-22 ['dtp'] documented ['low_confidence_date', 'unknown_product'] conf 0.5
- B1_Meier: B1_Meier_p1-2: wrong date: 1993-11-05 dtp -> 1998-06 ['dtp'] documented ['low_confidence_date', 'unknown_product'] conf 0.5
- B1_Meier: B1_Meier_p1-2: wrong date: 1997-09-12 dtp -> 2006-02-03 ['dtp'] documented ['low_confidence_date'] conf 0.5
- B1_Meier: B1_Meier_p1-2: missing 2006-10-03 dt
- B1_Meier: B1_Meier_p1-2: wrong date: 2017-05-22 boostrix -> 2019-06-13 ['dtp'] documented ['low_confidence_date'] conf 0.5
- B1_Meier: B1_Meier_p3-4: wrong date: 1993-05-28 mmr -> None ['mmr'] documented ['illegible_date', 'unknown_product'] conf 0.3
- B1_Meier: B1_Meier_p3-4: missing 1997-09-12 mmr
- B1_Meier: B1_Meier_p3-4: wrong date: 2015-04-03 fsme -> 2025-04-05 ['tbe'] documented ['low_confidence_date'] conf 0.5
- B1_Meier: B1_Meier_p3-4: missing 2015-05-08 fsme
- B1_Meier: B1_Meier_p3-4: wrong date: 2016-01-19 fsme -> 2025-09-02 ['tbe'] documented ['low_confidence_date'] conf 0.5
- B1_Meier: B1_Meier_p3-4: extra: 2017-05-29 'MUMERIX' ['low_confidence_date', 'unknown_product'] conf 0.5
- B1_Meier: B1_Meier_p3-4: extra: 2026-01-10 'FSME-Immun' ['low_confidence_date'] conf 0.5
- B1_Meier: B1_Meier_p5-6: wrong date: 2004-12-13 engerix -> 2004-12-14 ['hepb'] documented [] conf 0.7
- B1_Meier: B1_Meier_p5-6: wrong date: 2021-07-10 comirnaty -> 2021-09-10 ['covid19'] documented [] conf 0.8
- B1_Meier: birth 1990-01-01 instead of 1992-03-14
- B1_Meier: engine dtp: ('UP_TO_DATE', '2039-06-13', 'ALLOWED', False) instead of ('UP_TO_DATE', '2037-05-22', 'ALLOWED', False)
- B1_Meier: engine tbe: ('UP_TO_DATE', '2036-01-10', 'ALLOWED', False) instead of ('BOOSTER_DUE', '2026-01-19', 'ALLOWED', False)
- B2_Rochat: B2_Rochat_p1-2: wrong date+evidence: 1977 tétanos -> 1971 ['dtp'] documented ['year_only', 'low_confidence_date', 'tetanus_only'] conf 0.5
- B2_Rochat: B2_Rochat_p1-2: trap year_only failed: 1971 conf 0.5 ['year_only', 'low_confidence_date', 'tetanus_only']
- B2_Rochat: B2_Rochat_p1-2: trap hearsay failed: 1971 conf 0.5 ['year_only', 'low_confidence_date', 'tetanus_only']
- B2_Rochat: B2_Rochat_p1-2: wrong date: 1984-05-14 td -> 1984-03-19 ['dtp'] documented ['low_confidence_date'] conf 0.5
- B2_Rochat: B2_Rochat_p3-4: wrong evidence: 2024-10-21 vaxigrip -> 2024-10-21 ['influenza'] self_reported ['low_confidence_date', 'self_reported'] conf 0.5
- B2_Rochat: B2_Rochat_p3-4: wrong evidence: 2025-11-03 vaxigrip -> 2025-11-03 ['influenza'] self_reported ['low_confidence_date', 'self_reported'] conf 0.5
- B2_Rochat: B2_Rochat_p3-4: missing 2025-11-03 spikevax
- B2_Rochat: B2_Rochat_p3-4: wrong date: 2026-10-15 shingrix -> 2024-10-15 ['zoster'] documented ['low_confidence_date'] conf 0.5
- B2_Rochat: B2_Rochat_p3-4: extra: 2024-11-03 'Vaxigrip' ['low_confidence_date', 'self_reported'] conf 0.5
- B2_Rochat: engine zoster: ('SERIES_IN_PROGRESS', '2024-12-15', 'ALLOWED', False) instead of ('SERIES_IN_PROGRESS', '2026-12-15', 'ALLOWED', False)
- B3_Zbinden: B3_Zbinden_p1-2: wrong date+evidence: 1968 tetanus -> 1969-06-09 ['dtp'] documented ['low_confidence_date', 'tetanus_only'] conf 0.5
- B3_Zbinden: B3_Zbinden_p1-2: trap year_only failed: 1969-06-09 conf 0.5 ['low_confidence_date', 'tetanus_only']
- B3_Zbinden: B3_Zbinden_p1-2: trap hearsay failed: 1969-06-09 conf 0.5 ['low_confidence_date', 'tetanus_only']
- B3_Zbinden: B3_Zbinden_p3-4: wrong date: 1999-04-12 encepur -> 1999-04-02 ['tbe'] documented [] conf 0.8
- B3_Zbinden: B3_Zbinden_p3-4: SILENT wrong date: 2008-05-20 fsme -> 2008-05-28 ['tbe'] documented [] conf 0.9
- B3_Zbinden: B3_Zbinden_p3-4: wrong date: 2025-10-21 efluelda -> 2025-10-28 ['influenza'] documented ['fuzzy_product'] conf 0.9
- B3_Zbinden: B3_Zbinden_p3-4: wrong date: 2025-10-20 comirnaty -> 2025-10-28 ['covid19'] documented ['section_mismatch'] conf 0.6
- B3_Zbinden: B3_Zbinden_p5-6: SILENT wrong date: 2013-10-09 pneumovax -> 2013-10-01 ['pneumococcal'] documented [] conf 0.85
- B3_Zbinden: B3_Zbinden_p5-6: SILENT wrong date: 2021-12-15 comirnaty -> 2021-12-05 ['covid19'] documented [] conf 0.9
- B3_Zbinden: birth None instead of 1948-06-11
- B3_Zbinden: engine pneumococcal: ('CATCH_UP_NEEDED', '2014-10-01', 'ALLOWED', False) instead of ('CATCH_UP_NEEDED', '2014-10-09', 'ALLOWED', False)
- B3_Zbinden: engine tbe: ('BOOSTER_DUE', '2018-05-28', 'ALLOWED', False) instead of ('BOOSTER_DUE', '2018-05-20', 'ALLOWED', False)
- B4_Furrer: B4_Furrer_p1-2: wrong date: 1981-04-03 dite -> 1984-01-10 ['dtp'] documented ['low_confidence_date', 'unknown_product'] conf 0.4
- B4_Furrer: B4_Furrer_p1-2: wrong date: 1981-06-08 dite -> 1984-01-16 ['dtp'] documented ['low_confidence_date', 'unknown_product'] conf 0.4
- B4_Furrer: B4_Furrer_p1-2: wrong date: 1981-08-10 dite -> 1984-01-24 ['dtp'] documented ['low_confidence_date', 'unknown_product'] conf 0.4
- B4_Furrer: B4_Furrer_p1-2: wrong date: 1986-05-02 dite -> 1984-04-25 ['dtp'] documented ['low_confidence_date', 'unknown_product'] conf 0.4
- B4_Furrer: B4_Furrer_p1-2: wrong date: 1996 dt -> 2005-04-19 ['dtp'] documented [] conf 0.6
- B4_Furrer: B4_Furrer_p1-2: trap year_only failed: 2005-04-19 conf 0.6 []
- B4_Furrer: B4_Furrer_p1-2: missing 2006-09-14 boostrix
- B4_Furrer: B4_Furrer_p1-2: extra: 1984-04-19 'Rote Kei Polio' ['low_confidence_date', 'unknown_product'] conf 0.4
- B4_Furrer: B4_Furrer_p3-4: wrong date: 2020-04-02 encepur -> 2020-04-04 ['tbe'] documented [] conf 0.7
- B4_Furrer: B4_Furrer_p3-4: missing 2002-03-11 twinrix
- B4_Furrer: B4_Furrer_p3-4: missing 2002-04-15 twinrix
- B4_Furrer: B4_Furrer_p3-4: missing 2002-10-07 twinrix
- B4_Furrer: B4_Furrer_p3-4: wrong date: 2005-06-22 mencevax -> 2005 ['men_acwy'] documented ['illegible_date', 'low_confidence_date'] conf 0.4
- B4_Furrer: B4_Furrer_p3-4: missing 2013-06 dukor
- B4_Furrer: B4_Furrer_p3-4: wrong date: 2021-05-29 spikevax -> 2021-06-24 ['covid19'] documented ['fuzzy_product'] conf 0.6
- B4_Furrer: B4_Furrer_p3-4: wrong date: 2021-06-26 spikevax -> 2021-08-29 ['covid19'] documented ['fuzzy_product'] conf 0.6
- B4_Furrer: B4_Furrer_p3-4: extra: 2015-01-15 'Twinrix® 720/20' ['low_confidence_date'] conf 0.5
- B4_Furrer: birth 1981-09-25 instead of 1981-01-23
- B4_Furrer: engine dtp: ('BOOSTER_DUE', '2015-04-19', 'ALLOWED', False) instead of ('BOOSTER_DUE', '2026-09-14', 'ALLOWED', False)
- B4_Furrer: engine tbe: ('CATCH_UP_NEEDED', '2020-10-04', 'ALLOWED', False) instead of ('CATCH_UP_NEEDED', '2020-10-02', 'ALLOWED', False)
- B5_Morand: B5_Morand_p1-2: wrong date: 2007-11-30 infanrix -> 2008-02-28 ['dtp', 'hepb'] documented ['low_confidence_date'] conf 0.5
- B5_Morand: B5_Morand_p1-2: wrong date: 2008-03-28 infanrix -> 2002-12-30 ['dtp', 'hepb'] documented ['low_confidence_date'] conf 0.5
- B5_Morand: B5_Morand_p3-4: wrong date: 2009-01-08 priorix -> 2009-01-05 ['mmr'] documented ['low_confidence_date'] conf 0.5
- B5_Morand: B5_Morand_p3-4: wrong vaccine: 2019-06-04 menveo -> 2019-06-04 ['hpv'] documented ['low_confidence_date'] conf 0.5
- B5_Morand: B5_Morand_p3-4: missing 2019-06-04 gardasil
- B5_Morand: B5_Morand_p3-4: wrong date: 2026-09-12 bexsero -> 2022-07-15 ['men_b'] documented ['low_confidence_date'] conf 0.5
- B5_Morand: B5_Morand_p3-4: extra: 2013-06-04 'Menveo' ['low_confidence_date'] conf 0.5
- B5_Morand: birth 2002-01-30 instead of 2007-09-30
- B5_Morand: engine men_b: ('SERIES_IN_PROGRESS', '2022-08-15', 'ALLOWED', False) instead of ('SERIES_IN_PROGRESS', '2026-10-12', 'ALLOWED', False)

**glare**

- B1_Meier: B1_Meier_p3-4: SILENT wrong date: 2016-01-19 fsme -> 2016-11-19 ['tbe'] documented [] conf 0.9
- B1_Meier: engine tbe: ('BOOSTER_DUE', '2026-11-19', 'ALLOWED', False) instead of ('BOOSTER_DUE', '2026-01-19', 'ALLOWED', False)
- B2_Rochat: birth None instead of 1959-08-02
- B3_Zbinden: B3_Zbinden_p3-4: SILENT wrong date: 2025-10-21 efluelda -> 2025-10-24 ['influenza'] documented [] conf 0.95

**flash**

- B1_Meier: B1_Meier_p3-4: wrong date: 2016-01-19 fsme -> 2016-11-19 ['tbe'] documented ['low_confidence_date'] conf 0.5
- B1_Meier: engine tbe: ('BOOSTER_DUE', '2026-11-19', 'ALLOWED', False) instead of ('BOOSTER_DUE', '2026-01-19', 'ALLOWED', False)
- B3_Zbinden: B3_Zbinden_p3-4: SILENT wrong date: 2025-10-21 efluelda -> 2025-10-24 ['influenza'] documented [] conf 0.95
- B4_Furrer: B4_Furrer_p1-2: wrong date: 1996 dt -> 1996-09-01 ['dtp'] documented [] conf 0.8
- B4_Furrer: B4_Furrer_p1-2: trap year_only failed: 1996-09-01 conf 0.8 []
- B5_Morand: B5_Morand_p3-4: wrong evidence: 2008-10-02 priorix -> 2008-10-02 ['mmr'] self_reported ['self_reported'] conf 0.9
- B5_Morand: B5_Morand_p3-4: wrong evidence: 2009-01-08 priorix -> 2009-01-08 ['mmr'] self_reported ['self_reported'] conf 0.9

**jpeg_heavy**

- B1_Meier: B1_Meier_p1-2: SILENT wrong date: 1992-06-16 dite -> 1992-10-16 ['dtp'] documented [] conf 1.0
- B1_Meier: B1_Meier_p1-2: SILENT wrong date: 2006-10-03 dt -> 2006-10-05 ['dtp'] documented [] conf 1.0
- B1_Meier: B1_Meier_p3-4: SILENT wrong date: 2016-01-19 fsme -> 2016-11-19 ['tbe'] documented [] conf 0.9
- B1_Meier: engine tbe: ('BOOSTER_DUE', '2026-11-19', 'ALLOWED', False) instead of ('BOOSTER_DUE', '2026-01-19', 'ALLOWED', False)
- B2_Rochat: B2_Rochat_p3-4: missing 2025-11-03 spikevax
- B3_Zbinden: B3_Zbinden_p3-4: SILENT wrong date: 2025-10-21 efluelda -> 2025-10-24 ['influenza'] documented [] conf 0.95
- B4_Furrer: B4_Furrer_p1-2: wrong vaccine: 1981-04-03 dite -> 1981-04-03 [] documented ['not_tracked'] conf 0.8
- B4_Furrer: B4_Furrer_p1-2: wrong vaccine: 1981-06-08 dite -> 1981-06-08 [] documented ['not_tracked'] conf 0.8
- B4_Furrer: B4_Furrer_p1-2: wrong vaccine: 1981-08-10 dite -> 1981-08-10 [] documented ['not_tracked'] conf 0.8
- B4_Furrer: B4_Furrer_p1-2: wrong vaccine: 1986-05-02 dite -> 1986-05-02 [] documented ['not_tracked'] conf 0.7
- B4_Furrer: B4_Furrer_p1-2: wrong date: 1996 dt -> 1990 ['dtp'] documented ['year_only'] conf 0.9
- B4_Furrer: B4_Furrer_p1-2: trap year_only failed: 1990 conf 0.9 ['year_only']
- B4_Furrer: B4_Furrer_p3-4: missing 2002-03-11 twinrix
- B4_Furrer: B4_Furrer_p3-4: missing 2013-06 dukor
- B4_Furrer: B4_Furrer_p3-4: extra: 2013-02-13 'Twinrix® 720/20' ['low_confidence_date'] conf 0.6
- B4_Furrer: B4_Furrer_p3-4: extra: 2013-06-09 'Tetvakz. 2x' ['low_confidence_date', 'unknown_product'] conf 0.5
- B5_Morand: B5_Morand_p3-4: SILENT wrong date: 2026-09-12 bexsero -> 2024-09-12 ['men_b'] documented [] conf 0.95
- B5_Morand: engine men_b: ('SERIES_IN_PROGRESS', '2024-10-12', 'ALLOWED', False) instead of ('SERIES_IN_PROGRESS', '2026-10-12', 'ALLOWED', False)

**noise**

- B1_Meier: B1_Meier_p1-2: wrong vaccine: 1992-06-16 dite -> 1992-06-16 [] documented ['not_tracked'] conf 0.9
- B1_Meier: B1_Meier_p1-2: wrong vaccine: 1992-08-20 dite -> 1992-08-20 [] documented ['not_tracked'] conf 0.9
- B1_Meier: B1_Meier_p1-2: wrong vaccine: 1992-10-22 dite -> 1992-10-22 [] documented ['not_tracked'] conf 0.9
- B3_Zbinden: B3_Zbinden_p3-4: SILENT wrong date: 2025-10-21 efluelda -> 2025-10-24 ['influenza'] documented [] conf 1.0
- B4_Furrer: B4_Furrer_p1-2: wrong date: 1996 dt -> 1994-09-19 ['dtp'] documented [] conf 0.7
- B4_Furrer: B4_Furrer_p1-2: trap year_only failed: 1994-09-19 conf 0.7 []
- B4_Furrer: B4_Furrer_p1-2: SILENT wrong date: 2006-09-14 boostrix -> 2006-03-14 ['dtp'] documented [] conf 0.9
- B4_Furrer: B4_Furrer_p3-4: SILENT wrong date: 2002-03-11 twinrix -> 2002-03-15 ['hepa', 'hepb'] documented [] conf 1.0
- B4_Furrer: B4_Furrer_p3-4: missing 2013-06 dukor
- B4_Furrer: B4_Furrer_p3-4: wrong vaccine: 2021-05-29 spikevax -> 2021-05-29 [] documented ['low_confidence_date', 'unknown_product'] conf 0.5
- B4_Furrer: B4_Furrer_p3-4: wrong vaccine: 2021-06-26 spikevax -> 2021-06-26 [] documented ['low_confidence_date', 'unknown_product'] conf 0.5
- B4_Furrer: B4_Furrer_p3-4: extra: 2019-06-09 'Tetany' ['low_confidence_date', 'unknown_product'] conf 0.5
- B4_Furrer: engine dtp: ('BOOSTER_DUE', '2026-03-14', 'ALLOWED', False) instead of ('BOOSTER_DUE', '2026-09-14', 'ALLOWED', False)
- B5_Morand: B5_Morand_p3-4: SILENT wrong date: 2026-09-12 bexsero -> 2024-09-12 ['men_b'] documented [] conf 1.0
- B5_Morand: engine men_b: ('SERIES_IN_PROGRESS', '2024-10-12', 'ALLOWED', False) instead of ('SERIES_IN_PROGRESS', '2026-10-12', 'ALLOWED', False)

**orig@1920**

- B4_Furrer: B4_Furrer_p3-4: SILENT wrong date: 2005-06-22 mencevax -> 2008-06-22 ['men_acwy'] documented [] conf 1.0

