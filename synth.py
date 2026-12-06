"""FAKE data in the brief's format, with planted truths, to build/test before the real CSVs arrive.
Planted: hood H2 contamination (late SP, normal CSF), one CP splash, true infections, an antibiotics case,
late ICs, one failed run, retests. python synth.py fake_data"""
import sys, os, random
import numpy as np, pandas as pd
random.seed(7); np.random.seed(7)
out = sys.argv[1] if len(sys.argv) > 1 else "fake_data"; os.makedirs(out, exist_ok=True)
T = [("MB", "NM", "bacteria"), ("MB", "SP", "bacteria"), ("MB", "HI", "bacteria"), ("MB", "LM", "bacteria"), ("MB", "IC_B", "internal control"),
     ("V1", "HSV1", "virus"), ("V1", "VZV", "virus"), ("V1", "IC_V1", "internal control"),
     ("V2", "EV", "virus"), ("V2", "HHV6", "virus"), ("V2", "IC_V2", "internal control")]
tg = pd.DataFrame(T, columns=["panel", "target_code", "target_type"]); tg.to_csv(f"{out}/P-01_targets.csv", index=False, lineterminator="\n")
panels = ["MB", "MB", "V1", "MB", "V2", "MB", "MB", "V1", "MB", "MB", "V2", "MB"]
runs, ctrl, tests, cts, samples, csf = [], [], [], [], [], []
fam = ["Ben Salah", "Trabelsi", "Gharbi", "Jaziri", "Mansour", "Ayari", "Khelifi", "Sassi"]
depts = ["Urgences", "Pédiatrie", "Réanimation", "Neurologie", "Médecine", "Hématologie"]
tid = sid = 0; sample_ids = []
for i, pan in enumerate(panels):
    rid = f"R{i+1:02d}"; date = str(pd.Timestamp("2026-10-05") + pd.Timedelta(days=2*i))[:10]
    runs.append(dict(run_id=rid, run_date=date, panel=pan, operator=random.choice(["OP1", "OP2", "OP3"]),
                     thermocycler=random.choice(["TC-A", "TC-B"]), kit_lot=f"K{1+i//5}", extraction_lot=f"E{1+i//4}",
                     declared_status="INVALID" if i == 6 else "VALID"))
    codes = [t for p, t, _ in T if p == pan]
    for c in codes:
        ic = "internal control" in tg.set_index("target_code").loc[c, "target_type"]
        ctrl.append(dict(run_id=rid, control_type="CP", well="12", target_code=c, ct=round(np.random.normal(30 if ic else 27, .5), 1), cn_hood=None))
        ctrl.append(dict(run_id=rid, control_type="CN", well="11", target_code=c,
                         ct=round(np.random.normal(30, .5), 1) if ic else (None if i != 6 else (38.5 if c == "SP" else None)), cn_hood="H1"))
    hood = "H2" if i % 2 else "H1"
    for w in range(1, 11 if i % 3 else 10):
        tid += 1; sid += 1; s = f"S{sid:03d}"; sample_ids.append(s)
        tests.append(dict(test_id=f"T{tid:03d}", run_id=rid, sample_id=s, well=str(w), setup_hood=hood,
                          reported_result="", retest_of_test_id=None))
        wbc, prot, glu, gram, cult, abx = np.random.randint(0, 5), .3, .6, "aucun germe vu", "négative", "non"
        hit = {}
        if pan == "MB" and hood == "H2" and w in (3, 7) and i < 9:          # contamination
            hit = {"SP": round(np.random.uniform(38.5, 42.5), 1)}
        if pan == "MB" and i in (0, 5) and w == 2:                           # true infection
            hit = {"NM": 24.5}; wbc, prot, glu, gram, cult = 900, 2.1, .15, "cocci GN", "N. meningitidis"
        if pan == "MB" and i == 3 and w == 5:                                # antibiotics case
            hit = {"HI": 35.2}; wbc, prot, glu, abx = 60, .7, .45, "oui"
        if pan == "MB" and i == 11 and w == 6:                               # strong real NM ...
            hit = {"NM": 22.0}; wbc, prot, glu, gram, cult = 1500, 2.5, .1, "cocci GN", "N. meningitidis"
        if pan == "MB" and i == 11 and w == 7:                               # ... splashes into its neighbour
            hit = {"NM": 40.5}
        if pan in ("V1", "V2") and w == 4:
            v = [c for c in codes if not c.startswith("IC")][0]; hit = {v: 29.0}; wbc, prot = 120, .8
        for c in codes:
            if c.startswith("IC"):
                cts.append(dict(test_id=f"T{tid:03d}", target_code=c, ct=round(np.random.normal(30, .6) + (6 if (i, w) in [(2, 6), (8, 1)] else 0), 1)))
            else:
                cts.append(dict(test_id=f"T{tid:03d}", target_code=c, ct=hit.get(c)))
        samples.append(dict(sample_id=s, family_name="Haddad" if (pan == "MB" and ((i in (0, 5) and w == 2) or (i == 11 and w == 7))) else random.choice(fam),
                            age=np.random.randint(1, 85), department=random.choice(depts),
                            immunosuppression="oui" if np.random.rand() < .1 else "non", antibiotics=abx))
        csf.append(dict(sample_id=s, appearance="trouble" if wbc > 100 else "clair", wbc=wbc, protein=prot, glucose=glu, gram=gram, culture=cult))
# retests of two contaminated tests -> negative
for orig in [t for t in tests if t["setup_hood"] == "H2" and t["well"] == "3"][:2]:
    tid += 1; r = dict(orig); r.update(test_id=f"T{tid:03d}", run_id="R12", well="9", setup_hood="H1", retest_of_test_id=orig["test_id"])
    tests.append(r)
    for c in ["NM", "SP", "HI", "LM"]: cts.append(dict(test_id=r["test_id"], target_code=c, ct=None))
    cts.append(dict(test_id=r["test_id"], target_code="IC_B", ct=30.1))
for name, rows in [("P-02_runs", runs), ("P-03_run_controls", ctrl), ("P-04_tests", tests), ("P-05_ct_results", cts),
                   ("P-06_samples", samples), ("P-07_csf_lab", csf)]:
    pd.DataFrame(rows).to_csv(f"{out}/{name}.csv", index=False, encoding="utf-8-sig", lineterminator="\n")
pd.DataFrame([dict(date="2026-10-17", run_id="R07", event="CN signal SP, run invalidated"),
              dict(date="2026-10-10", run_id=None, event="coffee machine broken"),
              dict(date="2026-10-28", run_id=None, event="Contact tracing started: 3rd meningococcus in patients with the same family name")]).to_csv(f"{out}/P-08_lab_log.csv", index=False, lineterminator="\n")
pd.DataFrame([dict(file="all", column="see brief")]).to_csv(f"{out}/P-00_data_dictionary.csv", index=False, lineterminator="\n")
print("fake data ->", out, len(tests), "tests")
