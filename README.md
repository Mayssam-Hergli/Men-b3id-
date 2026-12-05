# ALETHEIA - Mayssam starter kit
pip install pandas numpy
python synth.py fake_data          # fake data in the brief's format (planted truths)
python run.py fake_data outputs    # -> outputs/verdicts.csv, verdicts_with_axes.csv, run_audit.csv, seal.json

REAL DATA: put the P-0x CSVs in a folder, run `python recon.py <folder>` to see real column names,
then edit ONLY engine/config.py (right-hand side of C = {...}), then `python run.py <folder>`.

Owner map: config/qc/rules/seal = Mayssam · load (full schema gate), stats, replay, fake_p09 = Youssef.
