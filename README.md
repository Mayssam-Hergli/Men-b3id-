# ALETHEIA: a lie detector for PCR results

BIOCRYPT 1.0 · Project Zero: *The Sterile Lie*. **All data are simulated. Nothing here is clinical.**

For every PCR test, ALETHEIA decides whether a "germ found" is a real infection, a lab contamination, or
undecidable. It explains why, with evidence (file · column), and seals inputs and verdicts in a Merkle root
so nobody can rewrite them afterwards.

## Run it in 1 command

```bash
pip install -r requirements.txt
python demo.py [data_folder]               # everything: verdicts, report, the case in numbers, then the dashboard
```

Step by step instead:

```bash
python run.py <data_folder> outputs/<name> # verdicts.csv + report.html/pdf + pitch_numbers.md + all tables
streamlit run app.py                       # the cockpit; opens on the digital twin (?page=0), ?page=4 opens a page directly
```

There's no real data yet? `python synth.py fake_data` builds a synthetic dataset with planted truths.
Tests: `pytest` (46 tests, ~30 s).

## The case in numbers (fake_data: our synthetic story, not a finding)

> **Alarm on run 5, 15 days before the contact tracing.**
> 118 tests judged, each with evidence · 7 probable contaminations · 10 justified inconclusive · Merkle root on the report.

The brief's sentence *"we would have raised the alarm on run N, X days before the contact tracing"* is computed by
`engine/replay.py::early_warning`. The contact-tracing date is read from the lab log (P-08) or typed in the app. With no
date, no number is shown. Every blank of the pitch deck is written to `outputs/<name>/pitch_numbers.md` on each run.

## The demo: 00 · Digital twin (`twin.py`)

The cockpit opens on a digital twin of the lab, driven by the real pipeline output:

| Tab | What it shows |
|---|---|
| 🏭 Lab replay | ▶ Play: runs in date order. Samples flow ward → operator → hood → thermocycler → run QC → verdict; the plate of the current run; a control-room feed (QC failures, CN blind spots, positives, lab log, alarms); the alarm monitor (past data only) |
| 🧪 Follow one sample | One test through 8 stations: reception, CSF lab, setup & plate, amplification (curves rebuilt from Ct), run QC, fingerprint, verdict, and its Merkle proof |
| 🎛 What-if | Move the weights and thresholds, re-run the verdict engine, see which verdicts move (nothing is saved) |
| 🔏 Tamper test | Change one Ct in P-05 (pipeline re-runs on a copy) or rewrite one verdict: the Merkle root changes |

## What you get in `outputs/`

| File | Content |
|---|---|
| `verdicts.csv` | **Deliverable L2**: `test_id, technical_validity, final_call, confidence, evidence, justification` |
| `pitch_numbers.md` / `.json` | Every blank of the pitch deck, filled from this data (alarm run, X days, contaminations, Merkle root) |
| `report.html` / `report.pdf` | Investigation report (deck design), opening with the case in numbers: conclusion, run audit, suspects before/after stratification, replay, undecidable cases + checks, family cluster + sequencing plan, thresholds, limits, Merkle root |
| `verdicts_with_axes.csv` | Verdicts + the 4 fingerprint axes, target, Ct, CSF signs |
| `run_audit.csv` | Recomputed vs declared run status, CP failures, CN signals, CN blind spots |
| `suspects_*.csv` | Rate tables, pairwise stratification (long + before/after), suspect ranking |
| `replay_*.csv` | Day-by-day timeline and first alarm per factor level |
| `schema_issues.csv`, `seal.json` | Schema gate report; SHA-256 per file + Merkle root |

## Architecture

```mermaid
flowchart LR
    subgraph IN[P-01 … P-08 CSVs]
      F[(targets · runs · controls · tests · Ct · samples · CSF · log)]
    end
    F --> L[load.py<br/>schema gate:<br/>files, columns, types,<br/>keys, joins, retests]
    CFG[[config.py<br/>ALL column names<br/>+ every threshold]] -.-> L & Q & RU & ST & RP
    L --> Q[qc.py<br/>recompute run status CP/CN<br/>CN blind spot · IC rule]
    L --> BIG[pipeline.py<br/>one row per test]
    Q --> BIG
    BIG --> RU[rules.py<br/>Contamination Fingerprint<br/>trace · splash · body · bench]
    RU --> V[verdicts.csv]
    RU --> ST[stats.py<br/>rates + Fisher<br/>pairwise stratification<br/>exact CMH · MH OR]
    ST --> RP[replay.py<br/>past-data-only alarms]
    V & ST & RP --> FI[findings.py<br/>follow-up checks<br/>family clusters]
    V --> SE[seal.py<br/>SHA-256 + Merkle root]
    FI & SE --> OUT[report/export.py<br/>HTML + PDF]
    FI & SE --> APP[app.py<br/>Streamlit cockpit]
```

| Module | Role |
|---|---|
| `engine/config.py` | **The only place to edit** for new data: column names (right-hand side of `C`), file tags, every threshold |
| `engine/load.py` | Reads P-0x files; schema gate returns human-readable ERROR/WARN/INFO issues; only missing files or columns block |
| `engine/qc.py` | Run audit (every CP target detected, no CN target detected), CN blind spot, IC rule (run median + k·MAD) |
| `engine/rules.py` | Verdict engine: 4-axis fingerprint → final call, confidence, evidence, justification |
| `engine/stats.py` | Suspect analysis: discovered factors, Fisher + BH, stratification of every pair, PERSISTS / DISAPPEARS / NOT_SEPARABLE |
| `engine/replay.py` | Replays runs in date order on past data only; first alarm per factor level |
| `engine/findings.py` | Recommended check per undecidable case; family clusters + sequencing plan |
| `engine/seal.py` | SHA-256 + Merkle root |
| `tests/fake_p09.py` | Renames every identifier, shuffles rows and columns, checks verdicts and top suspect are unchanged |

## The Contamination Fingerprint (rules.py)

| Axis | Inspired by | In plain words |
|---|---|---|
| Trace | decontam (Davis 2018) | Late Ct (a tiny constant dose) points to contamination |
| Splash | SCRuB (Austin 2023) | A stronger same-target well or the CP within 1.5 wells |
| Body disagrees | FilmArray ME false-positive studies | PCR says germ; cells, protein, glucose, Gram and culture say sterile. Gram only supports the PCR when its morphology matches the target |
| Bench | our stratification | The hood produces more positives without CSF support than the lab average |

Antibiotics before sampling or immunosuppression weaken the body axis, so those cases go to INCONCLUSIVE, never to contamination.
The same independent method also audits **negatives**: a PCR negative whose Gram shows bacteria or whose culture is
positive becomes `NEGATIVE_LIMITED` (possible false negative or organism outside the panel).

## How we generalise to P-09 (unseen data)

1. **Nothing is hard-coded.** No hood, lot, operator, run, test, sample or target value appears in the code.
   Hoods, factors, targets and their kind (bacteria / virus / IC from P-01) are discovered from the data.
   Column names live only in `engine/config.py`.
2. **Thresholds adapt to the data.** The IC limit is per run (median + k·MAD). The bench axis is relative to the lab's own
   average. Suspects are ranked with exact tests on whatever factors exist.
3. **Tested on renamed data.** `tests/fake_p09.py` renames every identifier (including target codes), shuffles rows and
   column order, and asserts 100% identical per-test verdicts, confidences, run statuses and top suspect (3 random seeds in pytest).
4. **Dirty data doesn't crash it.** Duplicates are deduplicated, orphan rows are flagged, unparseable values are treated as empty;
   all of this is reported on page ① and in `schema_issues.csv`.
5. **Other plate layouts.** Wells are parsed generically (`7`, `B7`), so splash distances work on 12-well strips or 96-well plates.

## Real data procedure

**Challenge files (P-01 … P-08 CSVs):**

```bash
python recon.py data/real            # see the real column names and every detected target
# edit ONLY engine/config.py (right-hand side of C = {...}) until the schema gate passes
python run.py data/real outputs/real
pytest && python tests/fake_p09.py data/real
```

**One long table instead (e.g. the workshop workbook `Jeu_donnees_microbiologie_clinique_MAJ.xlsx`):**

```bash
python tools/import_long.py data/real/<workbook>.xlsx data/real   # -> P-00 … P-07 CSVs next to it
python run.py data/real outputs/real
```

The adapter's column map is `LONG = {...}` in `engine/config.py`. It writes the target type and expected Gram
morphology into P-01, so that knowledge travels with the data (renamed codes keep their meaning), and it records
the source file's SHA-256 in P-00.

`data/real/` is git-ignored (competition data stays out of the public repo).

### Reference knowledge (optional): `reference/targets_reference.csv`

Species knowledge that a lab tech knows by heart (meningococcus = Gram-negative diplococcus, HSV = virus, ...).
It lives in a CSV, **not in the code**, and is used only when the data itself doesn't say. A target that matches no row
(e.g. renamed P-09 codes) falls back to the generic rules. It lets the body axis check **Gram concordance**:
a Gram stain showing a *different* organism no longer "confirms" a PCR positive, it makes the case INCONCLUSIVE.

## Honesty rules built into the tool

- We say **association**. "Robust association" means it survives stratification by every other available factor; it is never called "cause".
- A suspect ranking is re-run with a **verdict-free outcome** to rule out circular reasoning; both results are shown.
- `INCONCLUSIVE` comes with a concrete recommended check.
- PCR proves a species, never a strain: the family cluster gets a sequencing plan, not a verdict.
- Every AI suggestion is logged in [`AI_LEDGER.md`](AI_LEDGER.md) with how it was verified.
