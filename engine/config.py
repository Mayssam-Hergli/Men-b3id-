"""ONE place to adapt to the real files. Change names on the right only.
No hood / lot / ID / target values are hard-coded anywhere (P-09 rule)."""
FILES = {"targets": "P-01", "runs": "P-02", "controls": "P-03", "tests": "P-04",
         "ct": "P-05", "samples": "P-06", "csf": "P-07", "log": "P-08"}
C = {  # logical name -> real column name
    # targets
    "t_code": "target_code", "t_panel": "panel", "t_kind": "target_type",   # kind: bacteria/virus/IC
    # runs
    "run": "run_id", "date": "run_date", "operator": "operator", "cycler": "thermocycler",
    "kit_lot": "kit_lot", "ext_lot": "extraction_lot", "declared": "declared_status",
    # controls
    "ctrl_type": "control_type", "ctrl_hood": "cn_hood",
    # tests
    "test": "test_id", "sample": "sample_id", "well": "well", "hood": "setup_hood",
    "reported": "reported_result", "retest_of": "retest_of_test_id",
    # ct
    "ct": "ct",
    # samples
    "family": "family_name", "dept": "department", "immuno": "immunosuppression", "abx": "antibiotics",
    # csf
    "wbc": "wbc", "protein": "protein", "glucose": "glucose", "gram": "gram", "culture": "culture",
}
CT_MAX = 45.0                 # lab rule from the brief: Ct <= 45 = detected
IC_K_MAD = 3.0                # our IC rule: late if > run median + k*MAD (justify in report)
IC_MAD_FLOOR = 0.5
SPLASH_DIST = 1.5             # SCRuB default leak distance (wells)
SPLASH_MIN_DELTA_CT = 3.0     # source must be clearly stronger
# Clinical reference thresholds (textbook adult CSF norms; state them as our rule in the report)
WBC_HIGH, PROTEIN_HIGH, GLUCOSE_LOW = 10, 0.45, 0.40
W = {"trace": .25, "splash": .20, "body": .35, "bench": .20}   # fingerprint weights
