# Deliverables · BIOCRYPT 1.0

**All data are simulated. Nothing here is clinical.** The dataset is `fake_data`: 118 tests and 12 runs in the brief's format, used in place of the challenge files as agreed with the organisers. Rebuild it with `python synth.py fake_data`.

| # | Deliverable | Where |
|---|---|---|
| L1 | Analytical tool | `streamlit run app.py` (11 pages) · `python run.py fake_data outputs/fake` exports `report.html` and `report.pdf` |
| L2 | `verdicts.csv`, 118 tests | [`L2_verdicts.csv`](L2_verdicts.csv): `test_id, technical_validity, final_call, confidence, evidence, justification` |
| L3 | Investigation report, 2–3 pages | [`L3_rapport_enquete.tex`](L3_rapport_enquete.tex): compile with pdfLaTeX (Overleaf) |
| L4 | AI verification register | [`../AI_LEDGER.md`](../AI_LEDGER.md) |
| L5 | Defence | Interactive pitch [`../docs/index.html`](../docs/index.html) and [PDF](../docs/ALETHEIA_pitch.pdf) · demo video [`../video/ALETHEIA-demo.mp4`](../video/ALETHEIA-demo.mp4) |

Check: `python run.py fake_data outputs/fake` regenerates `verdicts.csv` identically, with Merkle root `2f937848…38685708`.
