<div align="center">

# ALETHEIA

### Never trust a Ct. Always verify.

A lie detector for PCR results. For every test, ALETHEIA says whether a "germ found" is a real infection, a lab contamination, or can't be decided. It shows why, file by file and column by column. Then it seals inputs and verdicts in one Merkle root, so nobody can rewrite them afterwards.

**BIOCRYPT 1.0 · Project Zero: *The Sterile Lie* · INSAT · Tunis** · all data simulated, nothing clinical

[Demo video (47 s)](video/ALETHEIA-demo.mp4) · [Quick start](#quick-start) · [Try it in 5 minutes](#try-it-in-5-minutes) · [Labelled honestly](#labelled-honestly) · [Technical overview](docs/overview.md) · [AI ledger](AI_LEDGER.md) · [Credits and AI use](#credits-and-ai-use)

</div>

![The digital twin of the PCR lab (simulated data) stopped at run 5 of 12: samples flow from the wards through operators, setup hoods and thermocyclers to a verdict; the hood H2 box is red with "ALARM · H2", and the control-room feed reads "ALARM hood = H2: 4/19 unexpected so far, none elsewhere, p=0.0199. Go and look."](assets/readme/hero.jpg)

<div align="center">

**118** simulated tests, each with a verdict and its evidence · **4** independent clues per positive · hood alarm at **run 5 of 12**¹ · **0** hard-coded IDs: same verdicts after renaming everything · **46** automated tests passing

<sub>¹ On our simulated data: 15 days before the contact tracing written in our simulated lab log, 14 days before the last unexpected positive. In 200 shuffled histories an alarm this early and this strong came up in <b>4 %</b>; <i>some</i> alarm came up in <b>70 %</b>. So an alarm means "go and look", not proof. Every number on this page has a source in <a href="docs/readme-facts.md">docs/readme-facts.md</a>.</sub>

</div>

---

## One meningococcus. Contact tracing started.

<img src="assets/readme/screen-plate-twin.jpg" align="right" width="44%" alt="Plate twin of run R04: wells coloured by setup hood, two probable contaminations in wells 3 and 7 from hood H2, the negative control prepared in another hood ('CN blind spot: H2')">

The brief's scenario: a hospital tests the fluid around the brain (CSF) for the germs of meningitis. In a healthy person this fluid is sterile. Over 3 weeks and 12 runs, unexpected bacterial positives appear across unrelated wards. One meningococcus triggers contact tracing. Three patients with the same family name test positive on different dates.

### Now imagine you are the lab.

PCR is extremely sensitive: one invisible speck of DNA is enough to say "germ found". It cannot tell whether that DNA came from the patient or from the bench.

- **A late Ct is not proof.** It can be a contaminant trace, or a real infection with a low load.
- **A clean negative control proves only its own hood.** If it was prepared in another hood, the samples' hood is a blind spot.
- **"Operator A looks guilty"** may only mean that A always used hood 2.
- **A results file can be edited** after the fact, and nobody would know.

**ALETHEIA reads the lab's files, judges every test with four independent clues, re-checks every suspect inside every other factor, and seals the result. It warns; the technician decides.**

<br clear="right">

<sub>Right: "04 · Plate twin", run R04. Two late SP positives in hood H2; the CN was prepared in H1, so H2 has no negative control on this run.</sub>

---

## 01 · Every test. A verdict and its proof.

<table>
<tr>
<td width="50%" align="center"><img src="assets/readme/screen-verdicts.jpg" alt="Verdicts page: 7 confirmed positive, 7 probable contamination, 10 inconclusive, 2 negative limited, 92 negative reliable; a filterable table with confidence and justification per test"><br><b>"02 · Verdicts"</b><br><sub>118 rows, filters by call, run and hood, download <code>verdicts.csv</code></sub></td>
<td width="50%" align="center"><img src="assets/readme/screen-evidence.jpg" alt="Evidence map: each input file and column on the left linked to the verdicts it supports on the right"><br><b>"08 · Evidence map"</b><br><sub>every verdict linked to the files and columns behind it</sub></td>
</tr>
</table>

The deliverable is one row per test: `test_id, technical_validity, final_call, confidence, evidence, justification`. Evidence is cited as `file · column`, with the real column names from `engine/config.py`.

| Simulated data (118 tests) | Count |
|---|---|
| `CONFIRMED_POSITIVE` | 7 |
| `PROBABLE_CONTAMINATION` | 7 |
| `INCONCLUSIVE`, each with a recommended check | 10 |
| `NEGATIVE_LIMITED` | 2 |
| `NEGATIVE_RELIABLE` | 92 |

All 118 verdicts carry evidence and a justification. A well-justified `INCONCLUSIVE` beats a confident wrong answer.

---

## 02 · Four clues. Never just one.

<p align="center"><img src="assets/readme/diagram-fingerprint.svg" width="100%" alt="Contamination Fingerprint: trace (late Ct), splash (stronger same-target well or positive control within 1.5 wells), body (CSF infection signs missing) and bench (hood enriched in low-support positives), weighted 0.25, 0.20, 0.35, 0.20 into one score; 0.55 or more without antibiotics gives PROBABLE_CONTAMINATION"></p>

The **Contamination Fingerprint** translates two microbiome tools to everyday PCR: **decontam** (Davis 2018) for the constant trace, **SCRuB** (Austin 2023) for the 1.5-well splash. The **body** clue follows the meningitis panel false-positive studies: PCR says germ, but cells, protein, glucose, Gram and culture say sterile. The **bench** clue is our own stratification.

<table>
<tr>
<td width="60%"><img src="assets/readme/screen-radar.jpg" alt="Fingerprint radar: T002, NM Ct 24.5, 5/5 CSF signs, score 0.00, confirmed positive, draws a dot; T113, NM Ct 40.5, 0/5 CSF signs, splash from well 6, hood H2, score 0.87, probable contamination, draws a wide shape"></td>
<td>

**Same germ, two shapes.** On "05 · Fingerprint radar", T002 and T113 both carry a meningococcus (NM).

- **T002:** Ct 24.5, 5/5 CSF infection signs, score **0.00** → `CONFIRMED_POSITIVE`.
- **T113:** Ct 40.5, 0/5 signs, a stronger signal in the next well, hood H2, CN blind spot, score **0.87** → `PROBABLE_CONTAMINATION`. "Infection not fully excluded."

**Antibiotics or immunosuppression never become contamination**: they send the case to `INCONCLUSIVE`. A Gram stain only supports the PCR when its morphology matches the target.

</td>
</tr>
</table>

---

## 03 · Recompute the run. Don't take its word.

<img src="assets/readme/screen-run-audit.jpg" align="right" width="46%" alt="Run audit: 12 runs, 1 not valid when recomputed, 0 disagreements with the lab, 6 runs with a CN blind spot, and the internal control Ct per test against each run's median + k·MAD limit">

ALETHEIA rebuilds each run's status from its controls instead of trusting "VALID":

| Check | Rule |
|---|---|
| Positive control (CP) | every target must light up |
| Negative control (CN) | no target may light up |
| CN blind spot | the CN was prepared in another hood than the samples |
| Internal control (IC) | late if above the run's median + 3·MAD (our rule; the kit sets none) → `REDUCED_SENSITIVITY`, negatives become `NEGATIVE_LIMITED` |

Simulated data: 1 run recomputed INVALID (the lab agreed), CN blind spot on 6 of 12 runs. Workshop data: RUN08 and RUN09 recomputed INVALID while the lab wrote "À vérifier", and the blind spot is on all 10 runs.

<br clear="right">

---

## 04 · Guilty, or just nearby?

<table>
<tr>
<td width="50%" align="center"><img src="assets/readme/suspects-simulated.jpg" alt="Suspects on simulated data: top suspect hood H2, 8/58 unexpected positives vs 0% elsewhere, Fisher p=0.00262; before/after controlling for operator: OR 20.4 p 0.00262 before, OR 7.6 p 0.00314 after, PERSISTS"><br><b>Simulated data: a suspect</b><br><sub>hood H2, 8/58 vs 0 % elsewhere · OR 20.4 → 7.6 inside each operator: "PERSISTS"</sub></td>
<td width="50%" align="center"><img src="assets/readme/suspects-workshop.jpg" alt="Suspects on the workshop data: 'No factor level is enriched in unexpected positives (16 events): no suspect'; operator controlled for cycler: OR 1.1 p 0.563 before, OR 1.2 p 0.515 after"><br><b>Workshop data: no suspect</b><br><sub>"No factor level is enriched in unexpected positives (16 events): no suspect."</sub></td>
</tr>
</table>

"Suspects" computes the unexpected-positive rate for every factor the data holds (hood, operator, cycler, kit lot, extraction lot, well, ward, week…). Then it re-checks each suspect **inside every level of every other factor**, with an exact stratified test (exact Cochran-Mantel-Haenszel).

- **PERSISTS:** still enriched inside the strata. **DISAPPEARS:** the other factor explains it. **NOT_SEPARABLE:** the data cannot tell them apart.
- On simulated data, hood H2 is a **robust association**: it survives every other factor. We never write "cause".
- **Sensitivity check:** with an outcome that ignores our verdicts (CSF signs only), the top suspect becomes well 7, and H2 stays robust at rank 2. Both are shown.
- The exact test matches an independent brute-force enumeration to 2.8e-17 ([`tools/verify_ledger.py`](tools/verify_ledger.py)).

The right-hand result matters as much as the left: on data with no planted culprit, ALETHEIA names none.

---

## 05 · Seen in time. Said with its odds.

<img src="assets/readme/screen-replay.jpg" width="100%" alt="Replay page: the unexpected-positive rate of hood H2 against the rest of the lab, run by run; a dashed red line marks the alarm at R05; a table lists the first alarm per factor level">

"07 · Replay" plays the runs in date order, as if ALETHEIA had been live, using **past data only**. An alarm needs ≥ 3 unexpected positives, ≥ 2× the rest of the lab and a one-sided Fisher p < 0.05.

| Simulated data | Result |
|---|---|
| First alarm on hood H2 | after **run 5 of 12** (R05): 4/19 unexpected so far, none elsewhere, p = 0.0199 |
| Lead | **15 days** before the contact tracing in our simulated lab log (day 9 vs day 24); **14 days** before the last unexpected positive; 3 came after the alarm |
| Chance of an alarm this early and strong | **4 %** (8 of 200 shuffled histories) |
| Chance of *some* alarm at *some* point | **70 %** (141 of 200), so one alarm alone means little |

The workshop data raises no alarm at any point. Figures: [`tools/verify_ledger.py`](tools/verify_ledger.py), AI_LEDGER #9.

---

## 06 · One root. Edit a Ct, it breaks.

<p align="center"><img src="assets/readme/diagram-seal.svg" width="100%" alt="Merkle seal: 9 input files and 118 verdict rows, each hashed with SHA-256, folded into one Merkle root 2f937848…38685708 printed on the report; an edited Ct, a deleted row or a rewritten verdict changes the root"></p>

<table>
<tr>
<td width="55%"><img src="assets/readme/tamper-after.jpg" alt="Tamper test: T002's NM result set to not detected in P-05; the sealed root a8a0954b… and the new root 238095b3… differ, 'ROOT CHANGED: THE SEAL EXPOSES THE EDIT'; only P-05_ct_results.csv shows 'hash changed'; T002 moved from CONFIRMED_POSITIVE to NEGATIVE_LIMITED"></td>
<td>

**Try to cheat.** In the twin's "Tamper test", we erased T002's meningococcus result in P-05. ALETHEIA re-ran on a **temporary copy**.

- The root changed: "ROOT CHANGED: THE SEAL EXPOSES THE EDIT".
- Only `P-05_ct_results.csv` shows "hash changed".
- T002 moved from `CONFIRMED_POSITIVE` to `NEGATIVE_LIMITED`: its CSF still shows bacteria, so the negative is flagged.

<sub>This capture predates the contact-tracing line added to the simulated lab log on 6 Dec; the sealed root is now <code>2f937848…</code>. The behaviour is the same.</sub>

Every verdict also has its own Merkle proof, replayed from its leaf to the root in "Follow one sample".

</td>
</tr>
</table>

---

## 07 · The lab, replayed.

The cockpit opens on "00 · Digital twin". It only **shows** what the engine computed: it adds no rule and changes no verdict ([`tests/test_twin.py`](tests/test_twin.py), 7 tests).

<table>
<tr>
<td width="50%" align="center"><img src="assets/readme/twin-sample.jpg" alt="Follow one sample, station 04 Amplification for T113: curves for IC_B Ct 30.2, NM Ct 40.5 and the CP NM Ct 27.1, with the caption 'Curves are reconstructed from the Ct values for illustration'"><br><b>"Follow one sample"</b><br><sub>8 stations, reception to seal. The curves are <b>rebuilt from Ct for illustration</b>, and the screen says so.</sub></td>
<td width="50%" align="center"><img src="assets/readme/twin-whatif.jpg" alt="What-if with the body weight set to 0: 4 verdicts change, -4 contamination calls, 0 confirmed positives; T016, T036, T051 and T055 go from PROBABLE_CONTAMINATION to INCONCLUSIVE"><br><b>"What-if"</b><br><sub><code>body</code> weight 0 → "4 verdicts that change", "−4 contamination calls". Nothing is saved.</sub></td>
</tr>
</table>

- **"Lab replay":** "Play the lab" runs the 12 runs in date order. Samples flow ward → operator → hood → thermocycler → run QC → verdict, with the plate and a control-room feed. A verdict shown at run *k* is ALETHEIA's final one, so the replay shows *when the lab would have seen the alarm*, not when it would have given that verdict.
- **"What-if":** move the 4 weights, the CSF thresholds, the splash reach or the bench cut-off. The decision cut-offs (0.40 / 0.55) stay fixed in `rules.py`.
- **"Tamper test":** see §06.

---

## 08 · Rename everything. Same verdicts.

The jury tests on a sealed dataset, P-09, that nobody has seen. Nothing in the code names a hood, lot, operator, run, test, sample or target.

| Check | How |
|---|---|
| No hard-coded identifiers | column names live only in `engine/config.py`; factors and targets are discovered from the data |
| Thresholds adapt | IC limit per run (median + k·MAD); bench clue relative to the lab's own average |
| Renamed and shuffled data | [`tests/fake_p09.py`](tests/fake_p09.py) renames every identifier, shuffles rows and columns, and asserts **100 % identical** verdicts, confidences, run statuses and top suspect (3 seeds, plus the workshop data) |
| Dirty data | duplicates, orphan rows and unreadable values are reported by the schema gate ("01 · Data & schema gate"), not crashed on |
| Another file layout | [`tools/import_long.py`](tools/import_long.py) turns one long table (the workshop workbook) into P-00…P-07 |

Species knowledge (meningococcus = Gram-negative diplococcus…) lives in an optional CSV, [`reference/targets_reference.csv`](reference/targets_reference.csv), never in code. An unknown target falls back to the generic rules.

---

## 09 · Bonus: a hood that proves it was cleaned.

<p align="center"><img src="assets/readme/diagram-blackbox.svg" width="100%" alt="BlackBox states: ALETHEIA flags a hood, the box turns red QUARANTINED, a measured UV run with the sash closed turns it yellow AWAITING_CN, the next clean negative control turns it green CLEAR; a dirty CN sends it back"></p>

The **BlackBox** ([`blackbox/`](blackbox/README.md)) is ESP32 firmware for a hood, built for the TSYP kit. It uses an INA226 on the UV lamp's DC supply, a reed switch on the sash, a check-in button, a DS18B20 on a small heater block, an OLED and 3 LEDs. It turns "the hood was cleaned" into signed, hash-chained events (Ed25519 + SHA-256 chain), sent over MQTT.

**Status, said plainly:** the firmware compiles with PlatformIO (AI_LEDGER #24). It has **not been flashed** on real hardware yet. The event verifier passes 5 tests on a log **generated in Python**, not captured from a board.

---

## Architecture

```mermaid
flowchart LR
  IN[("P-00 … P-08 CSVs<br/>targets · runs · controls · tests<br/>Ct · samples · CSF · lab log")] --> L["load.py<br/>schema gate"]
  CFG[["config.py<br/>column names + every threshold"]] -.-> L
  L --> Q["qc.py<br/>run audit · CN blind spot · IC rule"]
  L --> BIG["pipeline.py<br/>one row per test"]
  Q --> BIG
  BIG --> RU["rules.py<br/>Contamination Fingerprint"]
  RU --> V["verdicts.csv"]
  RU --> ST["stats.py<br/>rates · Fisher · exact stratification"]
  ST --> RP["replay.py<br/>past-data-only alarms"]
  V --> SE["seal.py<br/>SHA-256 + Merkle root"]
  V & ST & RP --> FI["findings.py<br/>checks · family clusters"]
  FI & SE --> OUT["report/export.py<br/>HTML + PDF"]
  FI & SE --> APP["app.py + twin.py<br/>Streamlit cockpit"]
```

Module by module, and every output file: [docs/overview.md](docs/overview.md).

---

## Quick start

Python 3 and a terminal (tested with Python 3.13 only). Every line below ran on 6 Dec 2026 on Windows 11.

One command does it all (teammates' `demo.py`: pipeline, report, the case in numbers, then the dashboard; not re-run for this README): `python demo.py fake_data`. Step by step:

```bash
git clone https://github.com/Mayssam-Hergli/Men-b3id-.git aletheia
cd aletheia
pip install -r requirements.txt
python synth.py fake_data                 # builds the simulated dataset: 118 tests, planted truths
python run.py fake_data outputs/fake      # verdicts.csv, report.html/.pdf, pitch_numbers.md and every table
streamlit run app.py                      # the cockpit, on http://localhost:8501
```

`run.py` prints the run audit, the verdict counts, the top suspect, the replay and the Merkle root (`2f937848…38685708` on `fake_data`). The PDF report needs Chrome or Edge installed.

**Tests:** `python -m pytest -q` → **46 passed** in about 30 s. The renaming test alone: `python tests/fake_p09.py fake_data` → "FAKE P-09 PASSED".

### Try it in 5 minutes

1. **Pick the data.** In the sidebar, set "Dataset folder" to `fake_data`. (The default, `data/real`, is the workshop data.)
2. **Watch the alarm.** On "Lab replay", click "Play the lab", or drag "Run" to R05 · 13 Oct. Look at the hood H2 box turning red and the "Control-room feed" line "ALARM hood = H2 … Go and look."
3. **Follow one sample.** Open "Follow one sample", choose `T113 · NM`, and click "Next station" through all 8 stations. Station 08 shows its Merkle proof.
4. **Move a knob.** On "What-if", drag `body` to 0 and click "Re-run the verdict engine". Look at "4 verdicts that change": four contaminations become inconclusive, because the body clue was carrying them.
5. **Try to cheat.** On "Tamper test", keep `T002`, `NM`, set "New Ct" to 0, and click "Tamper and re-run". Look for "ROOT CHANGED" and the single "hash changed" row.
6. **Compare the datasets.** Open "06 · Suspects", then switch "Dataset folder" to `data/real`: "no suspect".

Deep links: `?page=4` opens "04 · Plate twin" directly (`?page=0` … `?page=10`).

<details>
<summary><b>Other commands</b></summary>

```bash
python run.py data/real outputs/real                     # the workshop dataset
python recon.py data/real                                # real column names and every detected target
python tools/import_long.py <workbook>.xlsx <folder>     # one long table -> P-00 … P-07 CSVs
python tools/verify_ledger.py fake_data data/real        # cross-checks behind AI_LEDGER #1, #2, #3, #9 (~1 min per dataset)
```

New data with other column names: edit only the right-hand side of `C = {...}` in `engine/config.py` until the schema gate passes. Full procedure: [docs/overview.md](docs/overview.md#real-data-procedure).

</details>

<details>
<summary><b>The investigation report</b> (<code>outputs/report.html</code>)</summary>
<br>
<img src="assets/readme/report.jpg" width="70%" alt="First page of the investigation report: 'SIMULATED DATA · NOT CLINICAL', Merkle root, conclusion, verdict bar, run and control audit, suspects">

Conclusion, verdicts, run audit, suspects before and after stratification, replay, undecidable cases with their checks, family cluster with a sequencing plan, thresholds, limits, and the Merkle root.

</details>

---

## Labelled honestly

| What you see | What it really is |
|---|---|
| `fake_data/` (118 tests, 12 runs) and every screenshot on this page | **Simulated by us.** `synth.py` (seed 7) builds it in the brief's format with planted truths: hood H2 contamination, a CP splash, true infections, an antibiotics case, late ICs, one failed run. Finding H2 shows the tool works; it is not a discovery. |
| `data/real/` (80 tests, 10 runs) | **The organisers' simulated workshop dataset** (Formation 3, panel "MEningo-8 (panel fictif)"), despite the folder name. It is not real patient data, and not the challenge files. |
| The brief's scenario (12 runs, contact tracing, family name) | The story of the organisers' challenge files. Those files are **not in this repo**, and no figure on this page comes from them. |
| Amplification curves | **Illustration**, rebuilt from Ct. The data holds Ct, not fluorescence. |
| "15 days before the contact tracing" | The contact-tracing date comes from a line **we wrote** into our simulated lab log (P-08), or from a date typed in the app. With no date, no number is shown. |
| Thresholds (IC 3·MAD, CSF norms, weights, 0.40 / 0.55, alarm rule) | **Our rules**, each listed in `engine/config.py` and in the report, not a kit's or a guideline's. |
| BlackBox | Firmware **compiles** (AI_LEDGER #24); **not flashed**; verifier tested on a generated log. |
| National or hospital statistics | **None.** This page uses no Tunisian health statistic. |

## Limits

- **Association, not cause.** "Robust" means the link survives every other factor in the data. There was no intervention.
- **The replay over-alarms by chance:** 70 % of shuffled histories raise some alarm. Only the early, strong one (4 %) carries weight.
- **The suspect ranking partly reuses the hood** through the bench clue. This is why the verdict-free sensitivity check is always shown.
- **PCR proves a species, never a strain.** The family cluster gets a sequencing plan, not a verdict.
- **The seal detects changes per file and per verdict row**, not which cell changed.
- **Several AI suggestions still wait for a human check** (⏳ in [AI_LEDGER.md](AI_LEDGER.md)). Among them: the recommended-check wording, the Gram morphology table, and the sequencing-plan figures.
- **The BlackBox's lamp current proves the lamp was powered**, not that it delivered enough UV-C. Its `/cmd` topic is not authenticated yet.
- **The cockpit loads Archivo and Open Sans from Google Fonts.** Offline, it falls back to Arial.

---

## Credits and AI use

- **Science translated:** decontam (Davis et al., *Microbiome* 2018), SCRuB (Austin et al., *Nat Biotechnol* 2023), the meningitis panel false-positive studies (Zanella et al., *Front Cell Infect Microbiol* 2021; FilmArray ME reviews). Full list in the team brief, [`context/ALETHEIA_Team_Brief.pdf`](context/ALETHEIA_Team_Brief.pdf) §9.
- **Data:** the workshop workbook and notebook are by the BIOCRYPT 1.0 organisers (Formation 3). `fake_data` is ours.
- **Python:** pandas, NumPy, SciPy, Streamlit, Plotly, NetworkX, pyvis, openpyxl, pytest ([`requirements.txt`](requirements.txt)). statsmodels is used only by `tools/verify_ledger.py`.
- **Firmware:** PlatformIO, Arduino-ESP32, and the libraries INA226, OneWire, DallasTemperature, Adafruit SSD1306 and GFX, PubSubClient, ArduinoJson, and rweather/Crypto ([`platformio.ini`](blackbox/firmware/platformio.ini)).
- **AI use:** code and docs were written with the help of **Claude Code** (Anthropic). 19 of the first 28 commits (up to `69dbb8e`) carry a `Co-Authored-By: Claude` trailer, and this README was drafted with it too. Every AI claim is logged with how it was verified in [AI_LEDGER.md](AI_LEDGER.md) (32 entries). Every image here is a capture of this project's own app and report, or a diagram drawn for this page; none is AI-generated.

This project is not endorsed by the BIOCRYPT 1.0 organisers or INSAT.

## Team

Mohamed Amine Aissaoui · Mayssam Hergli · Youssef El Mhamdi

---

## Documentation

| Doc | What |
|---|---|
| [docs/overview.md](docs/overview.md) | Outputs, modules, the fingerprint table, P-09 generalisation, real-data procedure, honesty rules |
| [AI_LEDGER.md](AI_LEDGER.md) | Every AI suggestion, how it was verified, and its status |
| [blackbox/README.md](blackbox/README.md) | BlackBox wiring, build, MQTT topics, event format, limits |
| [context/ALETHEIA_Team_Brief.pdf](context/ALETHEIA_Team_Brief.pdf) | The case, the jury's scoring, the plan, the references |
| [docs/index.html](docs/index.html) · [docs/ALETHEIA_pitch.pdf](docs/ALETHEIA_pitch.pdf) | The interactive pitch deck and its PDF |
| [docs/readme-facts.md](docs/readme-facts.md) | The source of every number on this page |

## Layout

```
.
├── app.py · twin.py · ui_style.py   # Streamlit cockpit (11 pages) and its digital twin (page 00)
├── engine/            # config (all names + thresholds), load, qc, rules, stats, replay, findings, seal, pipeline
├── report/            # export.py: HTML + PDF investigation report
├── tests/             # pytest suite (46 tests) and fake_p09.py, the renaming test
├── tools/             # import_long.py (long table -> P-0x), verify_ledger.py (ledger cross-checks)
├── reference/         # targets_reference.csv: optional species knowledge, no names in code
├── data/real/         # the organisers' simulated workshop dataset + converted P-00 … P-07
├── blackbox/          # ESP32 firmware (PlatformIO) and the event verifier
├── context/           # the team brief (PDF)
├── docs/              # overview.md, readme-facts.md, the pitch deck (index.html + PDF)
├── video/             # the 47 s demo video, its captions, narration and build scripts
├── assets/readme/     # the images on this page
├── demo.py · run.py · synth.py · recon.py   # one-command demo, pipeline CLI, simulated-data builder, column recon
└── AI_LEDGER.md
```
