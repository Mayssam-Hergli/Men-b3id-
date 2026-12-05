# AI_LEDGER: AI verification register

BIOCRYPT 1.0 rule (section 8): every AI claim must be verified against the data or the literature and logged here.
A conclusion an AI proposed that we cannot justify with the data counts as **unverified**.

**Status legend:** ✅ kept · 🔧 fixed (AI was wrong or incomplete, we corrected) · ❌ rejected · ⏳ TO VERIFY (a human on the team must still check it before the pitch)

## Entry format

| Field | Content |
|---|---|
| **Proposed** | What the AI said or wrote (code, rule, claim, threshold) |
| **Verified how** | Test, data check, reference, hand calculation. Name the file, test or table |
| **Outcome** | ✅ / 🔧 / ❌ / ⏳, plus what we kept, changed or threw away and why |
| **Owner** | Who signs off |

### Example entries (format only; replace with real ones)

| # | Proposed | Verified how | Outcome | Owner |
|---|---|---|---|---|
| E1 | "A late Ct means contamination." | Brief §07: a late Ct is NOT automatically contamination. Checked our rules: Ct is one axis of four. | ❌ rejected as a stand-alone rule | M |
| E2 | IC threshold = fixed Ct 35 | The kit sets no IC threshold (brief §03/§07); a fixed value ignores run-to-run shifts. Replaced by run median + 3·MAD. | 🔧 fixed | Y |
| E3 | "Hood 2 causes the contamination." | Stratified by operator, lot, date: the association persists, but cause is not shown (no intervention). Wording changed to "robust association". | 🔧 fixed | Y |
| E4 | SCRuB default leak distance = 1.5 wells | Read Austin et al., Nat Biotechnol 2023, methods. | ✅ kept, cited | M |
| E5 | "Same family name = family outbreak." | Brief §07: same species ≠ same strain; PCR says nothing about relatedness. Replaced by a sequencing plan. | ❌ rejected | M |

---

## Real entries, this session (Claude Code, 5 Dec 2026, night)

Each row is a suggestion the AI (Claude) made while building the tool. "Verified how" lists what is already checked
automatically. ⏳ rows need a human before the pitch.

| # | Proposed by the AI | Verified how | Outcome | Owner |
|---|---|---|---|---|
| 1 | **Exact stratified test** for "is A still enriched after controlling for B": convolution of per-stratum hypergeometric distributions (exact form of Cochran-Mantel-Haenszel), instead of CMH chi² or permutations (`engine/stats.py::exact_stratified`). | `tests/test_aletheia.py::test_exact_stratified_equals_fisher_with_one_stratum`: with one stratum it equals one-sided Fisher exactly. Deterministic, so the renaming test passes. | ⏳ kept in code. **To verify:** cross-check 2-3 pairs against R `mantelhaen.test(exact=TRUE)` or statsmodels `StratifiedTable`. | Y |
| 2 | **Circularity warning.** The verdict's bench axis already uses the hood, so "unexpected = not CONFIRMED_POSITIVE" partly reuses the hood. The AI added a verdict-free outcome (detected + ≤1 CSF sign) as a sensitivity check. | On fake_data the top suspect is hood H2 with our outcome, but **well 7** with the verdict-free outcome (H2 still a robust association, rank 2). Both are printed in the app and report. | ⏳ kept. **To verify on real data:** which suspect leads under each definition; say both in the pitch if they differ. | M + Y |
| 3 | **"Association disappears" rule:** stratified Mantel-Haenszel log-OR < 50% of the crude log-OR (`ATTENUATION = 0.5`). A loss of significance alone is labelled `WEAKENED_LOW_POWER`, not "disappears". | `test_confounded_factor_disappears`: simulated operator confounded by hood comes out EXPLAINED / NO_SIGNAL, and the hood stays ROBUST. | ⏳ the 50% is an AI-chosen convention, not from a paper. **To verify:** be ready to justify it, or change it in `config.py`. | Y |
| 4 | **Bug found and fixed in AI code.** The first `PARTLY_SEPARABLE` rule counted strata with zero events as "no overlap", so wells with no positives made the hood look confounded with the well. | Inspected the H2-vs-well table by hand: every well contains both hoods. Rule changed to "both groups present in the stratum". | 🔧 fixed (commit "Suspect analysis…") | AI + Y |
| 5 | **`cn_blind_spot` is derived from the hood** (sample hood ≠ CN hood), so the pair is marked `BY_CONSTRUCTION` and is not counted as a rival explanation. | Logic: a blind spot hides contamination, it cannot create it. Without this, H2 was wrongly labelled "not separable". | ⏳ **To verify:** the team agrees with this reasoning. | M |
| 6 | **Schema gate tolerance.** Duplicate keys keep the first row; orphan rows are kept with a WARN; only missing files or columns block. | `test_schema_gate_tolerates_duplicates_and_orphans`, `test_schema_gate_blocks_missing_column`. | ⏳ **To verify on real data:** read every WARN on page ① and check no real row was silently dropped. | Y |
| 7 | **Runs with no control rows → NOT_VALIDATABLE.** Previously they were silently treated as VALID (`qc.audit_runs` + one line in `rules.py`). | Code review. The case doesn't occur in fake_data. | ⏳ **To verify:** agree with the rule. | M |
| 8 | **Family cluster definition:** a family name shared by ≥ 2 *different* patients who each have the *same* detected target. | fake_data: the planted 3-patient NM cluster ("Haddad") comes first. Families with different germs are excluded. | ⏳ **To verify** against the brief's wording (3 patients, same name, meningococcus, different dates). | M |
| 9 | **Replay alarm thresholds:** ≥ 3 events, ≥ 2× the rest of the lab, one-sided Fisher p < 0.05, on past data only, with the verdict-free outcome. | `test_replay_uses_past_only` (cumulative n is monotonic). On fake_data the alarm on hood H2 fires after run 5/12, 14 days before the last unexpected positive. | ⏳ AI-chosen thresholds; many levels are scanned, so false alarms are likely. **To verify:** wording "go and look", not "proof". | Y |
| 10 | **Recommended checks text** (`engine/findings.py::recommended_check`), e.g. "repeat with re-extraction or 1:10 dilution" for a late IC; "check blood cultures / antigen" when antibiotics were given. | Not verified: these are biology statements written by the AI. | ⏳ **Biology review needed (Mayssam).** | M |
| 11 | **Sequencing-plan details** (genogroup PCR → culture-free WGS with SWGA/capture → cgMLST + porA/fetA on PubMLST; sequence the CP strain; "about half of CSF specimens gave high-quality genomes"). | Taken from our team brief §5 and its references (J Clin Microbiol 2020 e01780-20; PMC11091911). | ⏳ **To verify** the "about half" figure in the cited paper before saying it on stage. | M |
| 12 | **Evidence citations use the real column names** from `config.py` (so remapping columns keeps the evidence map correct). Splash sources are scanned strongest-first, with ties broken by name, so row order never changes a verdict. | `tests/fake_p09.py`: 100% identical per-test verdicts after renaming every identifier and shuffling rows and columns (3 seeds). | ✅ kept | AI + Y |

### Session 2: real data (workshop workbook), 6 Dec 2026, ~01:00

| # | Proposed by the AI | Verified how | Outcome | Owner |
|---|---|---|---|---|
| 13 | **The data in `data/real` is the workshop dataset** (Formation 3: 10 runs, 80 CSF, panel "MEningo-8 (panel fictif)"), **not** the challenge P-01…P-08 (12 runs, 118 tests). No P-0x CSV exists on this machine. | Read the workbook's READ-ME + Dictionnaire_PCR sheets and the notebook outline; searched the disk. | ✅ fact. **To do:** get the challenge CSVs from the organisers' folder and rerun. | M |
| 14 | **Adapter `tools/import_long.py`** turns one long table into P-00…P-07 (test = run + sample; well per target kept; control rows → P-03). Column map in `config.py` (`LONG`). | 80 tests, 720 Ct rows, 20 control rows = sheet counts (8 samples x 10 runs, 9 targets). `test_long_table_adapter`. | ✅ kept | M |
| 15 | **Gram concordance (axis 3, body):** a Gram stain only supports a PCR target if its morphology matches (meningococcus = Gram− cocci, pneumococcus = Gram+ cocci, Listeria = Gram+ bacilli, E. coli / H. influenzae = Gram− bacilli). Discordant → cannot be CONFIRMED → INCONCLUSIVE + "identify the organism". Before: ANY organism on Gram confirmed the positive. | Workbook: CSF003 *N. meningitidis* + "Cocci Gram positif", CSF006 *S. pneumoniae* + "Bacilles Gram négatif", CSF038 *Listeria* + "Bacilles Gram négatif" were CONFIRMED before the fix. Tests `test_gram_concordance`, `test_real_data_rules`. | ⏳ **Biology check (Mayssam):** the morphology table in `reference/targets_reference.csv`. | M |
| 16 | **Species knowledge lives in `reference/targets_reference.csv`, not in code** (user hard rule: no target name in code). Used only when P-01 has no type / Gram columns; unknown targets fall back to the generic rule. | `tests/fake_p09.py` passes on fake data (renamed codes → fallback) and on real data (adapter writes the knowledge into P-01, so it survives renaming). | ⏳ **Team decision:** is a reference CSV acceptable to the jury's "no hard-coded target" rule? If not, delete the file: the tool still runs. | M + Y |
| 17 | **Contradicted negatives:** PCR negative + bacteria on Gram or positive culture → `NEGATIVE_LIMITED` ("possible false negative or organism outside the panel"). Answers brief Q5. | Workbook: 13 negatives on valid runs (e.g. RUN01-CSF007 culture *Positive*) were NEGATIVE_RELIABLE before. `test_real_data_rules`. | ⏳ **To verify:** a positive culture of a germ *outside* the panel is not a PCR failure; the wording says so. | M |
| 18 | **HSV1 + Gram-negative diplococci** (CSF043, CSF058): a viral target cannot explain bacteria on Gram → INCONCLUSIVE ("bacteria not explained by a viral target"). | Read both rows by hand; NM PCR is negative on those samples. | ⏳ to discuss in Q&A: possible missed meningococcus or a Gram reading error. | M |
| 19 | **Declared status in any language** ("Validé" / "À vérifier" / "Invalidé" → VALID / UNDECIDED / INVALID); "disagrees" only when the lab took a position. | Before: every run "disagreed" ("VALIDÉ" ≠ "VALID"). `test_declared_status_any_language`. Result: RUN08 (CN signal 37.8) and RUN09 (CP not detected) recomputed INVALID, the lab left them "À vérifier"; RUN10 "À vérifier" but its controls pass. | ✅ kept | M |
| 20 | **Per-run Ct threshold** from the data (`Threshold_Ct` = 40 here) instead of the brief's 45 when the column exists. | Max detected Ct in the workbook is 39.3, so no verdict changes on this data; the gate reports which threshold was used. | ⏳ **To verify:** for the challenge data, the brief's lab rule (45) applies unless P-02 carries its own threshold. | M |
| 21 | **Splash axis uses the well of the detected target** (this plate puts each sample's bacterial mix in row B, viral mix in row C, IC in row H) and a **generic CP row** (no target named) counts as containing every panel target. | RUN03-CSF024 *S. pneumoniae* Ct 39.3 in B1, next to the CP in A1 (Ct ~24) → splash flagged; antibiotics keep it INCONCLUSIVE, not contamination. | ⏳ **To verify:** that the workshop CP really contains all targets (its sheet only says "Contrôle positif"). | M |
