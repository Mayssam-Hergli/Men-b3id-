# README facts: every number, with its source

The root `README.md` uses **only** the facts in this table. Each row gives the value, how to reproduce it, and its label.
Re-run the commands after any engine change and update the value here **before** the README.

Base: branch `streamlit-digital-twin` at `b7c6f8f`, then re-run after merging `main` at `4941392` (rows M1–M4 override earlier values). App captures were taken at `b7c6f8f`. Runs on Windows 11, Python 3.13.14, 6 Dec 2026.

**Labels.** `SIMULATED-OURS`: `fake_data/`, built by `synth.py` (seed 7) with planted truths.
`SIMULATED-WORKSHOP`: the organisers' workshop dataset (Formation 3, panel "MEningo-8 (panel fictif)"), stored in `data/real/`
despite the folder name (AI_LEDGER #13). `CODE`: a property of the code, backed by a test. `NOT RUN HERE`: claimed in a repo doc,
not re-run for this README.

## Commands used

| Id | Command | Ran |
|---|---|---|
| A | `python synth.py fake_data` | ✅ prints `fake data -> fake_data 118 tests` |
| B | `python run.py fake_data outputs` | ✅ 5.3 s |
| C | `python run.py data/real outputs/real` | ✅ 4.4 s, 3 WARN, 0 ERROR |
| D | `python -m pytest -q` | ✅ **43 passed in 25.11 s** |
| E | `python tools/verify_ledger.py fake_data` and `python tools/verify_ledger.py data/real` | ✅ ~75 s each, writes `outputs/ledger_checks.md` |
| F | Ad hoc, not committed: `R = engine.pipeline.run(folder, with_stats=True)`, then `R["verdicts"]["final_call"].value_counts()`, `R["verdicts"]["technical_validity"].value_counts()`, non-empty `evidence` and `justification`, `R["run_audit"]`, `R["seal"]` | ✅ |

## Facts

| # | Fact | Value | Source | Label |
|---|---|---|---|---|
| T1 | Automated tests | **43 passed**, 0 failed, 0 skipped | D | CODE |
| T2 | Tests per file | `test_aletheia.py` 12 · `test_real_and_body.py` 19 · `test_twin.py` 7 · `test_blackbox_verify.py` 5 | `pytest --collect-only -q` | CODE |
| F1 | Tests judged (fake) | **118** tests, 12 runs | A, B (`seal.n_verdicts` = 118) | SIMULATED-OURS |
| F2 | Final calls (fake) | NEGATIVE_RELIABLE 92 · INCONCLUSIVE 10 · CONFIRMED_POSITIVE 7 · PROBABLE_CONTAMINATION 7 · NEGATIVE_LIMITED 2 | B, last block | SIMULATED-OURS |
| F3 | Technical validity (fake) | VALID 107 · RUN_INVALID 9 · REDUCED_SENSITIVITY 2 | F | SIMULATED-OURS |
| F4 | Every verdict has evidence + justification (fake) | 118 / 118 | F | SIMULATED-OURS |
| F5 | Every INCONCLUSIVE has evidence + justification (fake) | 10 / 10 | F | SIMULATED-OURS |
| F6 | Run audit (fake) | 1 run recomputed INVALID (R07, the lab also said INVALID), 0 disagreements, CN blind spot on 6 / 12 runs | B, run table | SIMULATED-OURS |
| F7 | Top suspect (fake) | hood H2: **8/58** unexpected positives (14 %) vs 0 % elsewhere, one-sided Fisher p = 0.00262, BH q = 0.0275, survives stratification by every other factor | B, `Top suspect:` line | SIMULATED-OURS |
| F8 | Verdict-free sensitivity check (fake) | top = well 7 (4/12, ROBUST, p = 0.0019); H2 still ROBUST at rank 2. Workshop: verdict-based none; verdict-free well B7 (2/10, ASSOCIATION_LOW_POWER, p = 0.0398, BH q = 1) | AI_LEDGER #2, E | SIMULATED-OURS |
| F9 | Replay alarm (fake) | hood H2 after **run 5 of 12** (R05, 2026-10-13), 4/19 unexpected, none elsewhere, p = 0.0199; **14 days before the last unexpected positive**; 3 came after it | B, `Replay:` line | SIMULATED-OURS |
| F10 | Other replay alarms (fake) | 5 factor levels alarmed in total; `cn_blind_spot = yes` fires at the same run 5 (it is derived from the hood, AI_LEDGER #5) | B, `replay_alarms.csv` | SIMULATED-OURS |
| F11 | Merkle root (fake) | `a8a0954bfdc641a2eb922d57fc4cf0c1ad55a4b80dfbc25e8be3d9b0ff5536a1` over 118 verdict rows + 9 input files | B, `seal.json` | SIMULATED-OURS |
| F12 | What-if example (fake) | Body weight 0 → 4 of the 7 PROBABLE_CONTAMINATION become INCONCLUSIVE | AI_LEDGER #29 | SIMULATED-OURS; reproduced in the app: "4 verdicts that change", "−4 contamination calls" (T016, T036, T051, T055) |
| W1 | Workshop data size | **80** tests, 10 runs, 720 Ct rows, 20 control rows | C, F, AI_LEDGER #6/#14 | SIMULATED-WORKSHOP |
| W2 | Final calls (workshop) | NEGATIVE_RELIABLE 33 · INCONCLUSIVE 28 · NEGATIVE_LIMITED 17 · CONFIRMED_POSITIVE 2 · PROBABLE_CONTAMINATION 0 | C | SIMULATED-WORKSHOP |
| W3 | Run audit (workshop) | RUN08 and RUN09 recomputed INVALID (lab: "À vérifier"); CN blind spot on 10 / 10 runs | C, AI_LEDGER #6/#19 | SIMULATED-WORKSHOP |
| W4 | Suspects (workshop) | "No factor level is enriched in unexpected positives (16 events): no suspect." | C, `Top suspect:` line | SIMULATED-WORKSHOP |
| W5 | Replay (workshop) | "No factor level crossed the alarm threshold at any point of the replay." | C | SIMULATED-WORKSHOP |
| W6 | Merkle root (workshop) | `be9a1a08…7201b845c` over 80 verdict rows + 8 files | C | SIMULATED-WORKSHOP |
| W7 | Schema gate (workshop) | 3 WARN: no P-08, no `family_name`, 2 generic control codes not in P-01 | C | SIMULATED-WORKSHOP |
| R1 | Replay null, any alarm | some level alarms at some point in **141/200 = 70 %** of shuffled histories (fake), 39/200 = 20 % (workshop; the real replay has 0 alarms) | E, AI_LEDGER #9 | SIMULATED |
| R2 | Replay null, alarm as early and strong as H2 | **8 / 200 = 4 %** (fake) | E, AI_LEDGER #9 | SIMULATED |
| R3 | Exact stratified test vs brute force | max difference 8.7e-19 (fake), 2.8e-17 (workshop); R `mantelhaen.test(exact=TRUE)` example: same S = 16, p = 0.03994 (value read from R's help page, R not run) | E, AI_LEDGER #1 | CODE |
| R4 | ATTENUATION sensitivity | 0.25 and 0.5 give identical labels on both datasets | E, AI_LEDGER #3 | CODE |
| P1 | Generalisation test | verdicts, confidences, run statuses and top suspect 100 % identical after renaming every identifier and shuffling rows and columns, 3 seeds; also on workshop data | `test_fake_p09_invariance`, `test_fake_p09_other_seeds`, `test_real_data_invariance` (D) | CODE |
| P2 | Hard-coded identifiers | none in code; species knowledge only in the optional `reference/targets_reference.csv` | `engine/config.py` header, AI_LEDGER #16 | CODE |
| S1 | Seal detects an edited input | `test_seal_detects_tampering`; tamper test on a copy: only P-05's hash changes, root differs | D, AI_LEDGER #31 | CODE |
| S2 | Merkle proof per verdict | replaying the proof from every leaf gives the sealed root | `test_merkle_proof_reproduces_the_sealed_root_for_every_verdict` (D) | CODE |
| S3 | Seal limit | detection is per file and per verdict row, not per cell | AI_LEDGER #31 | CODE |
| X1 | Fingerprint axes | 4: trace (decontam, Davis 2018), splash 1.5 wells (SCRuB, Austin 2023), body (FilmArray ME studies), bench (our stratification) | `engine/rules.py`, `engine/config.py` (`SPLASH_DIST`), brief §5 | CODE |
| X2 | Decision cut-offs | ≤ 0.40 to confirm, ≥ 0.55 for contamination; written in `rules.py`, not exposed in the what-if | AI_LEDGER #29 | CODE |
| X3 | Amplification curves | rebuilt from Ct for illustration (data holds Ct, not fluorescence); crossing = Ct to 1e-12 | `test_amp_curve_crosses_the_threshold_exactly_at_ct`, AI_LEDGER #28 | ILLUSTRATION |
| X4 | App pages | 11: `00 · Digital twin` … `10 · Seal & report` | `app.py` `PAGES` | CODE |
| X5 | Twin tabs | "Lab replay", "Follow one sample", "What-if", "Tamper test" | `twin.py` `st.tabs` | CODE |
| B1 | BlackBox hood states | QUARANTINED → AWAITING_CN → CLEAR, persisted across reboots | `blackbox/README.md`, `blackbox/firmware/src/main.cpp` | CODE |
| B2 | BlackBox thermal limits | cycles 40–55 °C, firmware latch 58 °C, KSD301 60 °C; `static_assert` refuses to build otherwise | `blackbox/firmware/include/config.h` l.39–47 | CODE |
| B3 | BlackBox UV dose | 900 s (`esp32`), 60 s (`demo`) | `config.h` l.33–35 | CODE |
| B4 | BlackBox event verifier | 5 tests: clean log passes; edited body, rehashed edit, other key, missing event caught; log generated in Python, not captured from a board | D, AI_LEDGER #25 | CODE |
| B5 | BlackBox build | compiles with PlatformIO (`pio run -e esp32`, `-e demo`); **not flashed on real hardware** | AI_LEDGER #24 | NOT RUN HERE (no `pio` on this laptop) |
| F13 | Before/after on screen (fake, "06 · Suspects") | hood H2 vs rest OR 20.4 · p 0.00262; inside each operator level OR 7.6 · p 0.00314 (exact MH, +0.5 correction); "PERSISTS" | app capture `suspects-simulated.jpg` | SIMULATED-OURS |
| F14 | Radar pair (fake, "05 · Fingerprint radar") | T002 NM Ct 24.5, 5/5 CSF signs, score 0.00, CONFIRMED_POSITIVE · T113 NM Ct 40.5, 0/5 signs, splash from well 6, H2 ×1.4, blind spot, score 0.87, PROBABLE_CONTAMINATION | app capture `screen-radar.jpg` | SIMULATED-OURS |
| F15 | Tamper test (fake) | T002 · NM set to not detected → root `238095b3…a8a89eefe`, only `P-05_ct_results.csv` "hash changed", T002 CONFIRMED_POSITIVE → NEGATIVE_LIMITED | app capture `tamper-after.jpg` | SIMULATED-OURS |
| F16 | Plate twin R04 (fake) | T032 SP Ct 41.8 well 3 and T036 SP Ct 38.5 → probable contamination, T034 HI Ct 35.2 → inconclusive; "CN blind spot: H2" | app capture `screen-plate-twin.jpg`, twin feed text | SIMULATED-OURS |
| F17 | Renaming test, standalone | `python tests/fake_p09.py fake_data` → "FAKE P-09 PASSED" | ran 6 Dec 2026 | CODE |
| W8 | Before/after on screen (workshop) | operator controlled for cycler: OR 1.1 · p 0.563 → OR 1.2 · p 0.515, "NO_CRUDE_ASSOCIATION" | app capture `suspects-workshop.jpg` | SIMULATED-WORKSHOP |
| Q1 | Quick start commands | all ran: `pip install -r requirements.txt`, `synth.py`, `run.py` (both datasets), `streamlit run app.py`, `pytest`, `fake_p09.py`, `recon.py data/real`, `tools/import_long.py` (to a temp folder), `tools/verify_ledger.py` | 6 Dec 2026, Windows 11, Python 3.13.14 | CODE |
| Q2 | PDF report | `report/export.py` prints the PDF with headless Chrome or Edge if one is found | `report/export.py` l.186–198 | CODE |
| X6 | Alarm rule | ≥ 3 unexpected positives, ≥ 2× the rest of the lab, one-sided Fisher p < 0.05, past runs only | `engine/config.py` `REPLAY_MIN_EVENTS`, `REPLAY_MIN_RATIO`, `REPLAY_ALPHA` | CODE |
| X7 | IC rule | late if > run median + 3·MAD (`IC_K_MAD = 3.0`), our rule; the kit sets none (brief §03/§07) | `engine/config.py` | CODE |
| X8 | Reference citations | Davis 2018, Austin 2023, Zanella 2021 | brief §9 | DOC |
| L1 | AI ledger | 32 real entries (+5 format examples); status mix ✅/🔧/⏳ per row | `AI_LEDGER.md` | DOC |
| G1 | Commits | 18 on `streamlit-digital-twin`: 13 by Mayssam Hergli, 5 by ymhamdi; 13 carry `Co-Authored-By: Claude` | `git shortlog -sne`, `git log --format=%b \| grep -ci co-authored-by: claude` | DOC |

## After merging main (4941392)

| # | Fact | Value | Source | Label |
|---|---|---|---|---|
| M1 | Tests | **46 passed** in 28.45 s | `python -m pytest -q` | CODE |
| M2 | Merkle root (fake) | `012cab2ba69f11a587a891b9a551774d2e1927662987b71f21e6f4f218bd247f` (lab log gained a contact-tracing line); verdict counts, top suspect and replay unchanged | `python run.py fake_data outputs/fake` | SIMULATED-OURS |
| M3 | Early warning (fake) | alarm run 5 of 12, day 9; contact tracing day 24 (28 Oct) from our simulated P-08; **15 days** | `outputs/fake/pitch_numbers.md` | SIMULATED-OURS |
| M5 | Merkle root (fake), CSVs written with LF line endings on every OS | `2f937848f3761aacafe51d3b93f6257dd84127634e42f8c134d13d1738685708`; counts unchanged (7 contamination, 10 inconclusive, 15 days); 46 passed | `python synth.py fake_data`, `python run.py fake_data outputs/fake`, branch `final/demo-video` | SIMULATED-OURS |
| V1 | Demo video | `video/ALETHEIA-demo.mp4`: 46.9 s, 1920×1080, 30 fps, H.264 + AAC, 8.6 MB | `ffprobe` | DOC |
| M4 | Commits / Claude trailers | from `git rev-list --count HEAD` and `git log --format=%b \| grep -ci co-authored-by: claude` at merge time | git | DOC |

## Kept out of the README, and why

| Claim | Where it appears | Why it is out |
|---|---|---|
| "10 unexpected bacterial positives across 6 departments", "118 tests" of the challenge | brief §1, pitch slide 2 | Describes the organisers' challenge files, which are **not in the repo** (AI_LEDGER #13). Our 118 are `fake_data`, built to the brief's shape. Used only as the story, labelled as the brief's scenario. |
| "14 days of early warning" with no condition | pitch slide 7 | It is 14 days before the **last unexpected positive** on simulated data, not before a contact tracing. Used only with that condition and with R1/R2. |
| "5 AI claims verified" | pitch slide 5 | The ledger has 32 real entries, several still ⏳. |
| "about half of CSF specimens gave high-quality genomes" | brief §9, AI_LEDGER #11 | Marked ⏳ to verify in the paper. |
| Any national or Tunisian health statistic | none | No citable source in the repo. |
