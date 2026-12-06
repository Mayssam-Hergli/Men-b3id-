"""ONE place to adapt to the real files. Change names on the right only.
No hood / lot / ID / target values are hard-coded anywhere (P-09 rule).
Every threshold below is OUR rule (not the kit's): each one is listed in the report with its justification."""
FILES = {"dictionary": "P-00", "targets": "P-01", "runs": "P-02", "controls": "P-03", "tests": "P-04",
         "ct": "P-05", "samples": "P-06", "csf": "P-07", "log": "P-08"}
FILE_LABEL = {"dictionary": "P-00_data_dictionary", "targets": "P-01_targets", "runs": "P-02_runs", "controls": "P-03_run_controls",
              "tests": "P-04_tests", "ct": "P-05_ct_results", "samples": "P-06_samples",
              "csf": "P-07_csf_lab", "log": "P-08_lab_log"}      # how files are cited in `evidence`
OPTIONAL_FILES = {"log", "dictionary"}                                          # pipeline runs without these
C = {  # logical name -> real column name
    # targets
    "t_code": "target_code", "t_panel": "panel", "t_kind": "target_type",   # kind: bacteria/virus/IC
    "t_gram_sign": "gram_sign", "t_gram_shape": "gram_shape",               # optional: expected Gram morphology
    # runs
    "run": "run_id", "date": "run_date", "operator": "operator", "cycler": "thermocycler",
    "kit_lot": "kit_lot", "ext_lot": "extraction_lot", "declared": "declared_status", "panel": "panel",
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
    # lab log
    "log_date": "date", "log_event": "event",
    # optional extras (used when present, never required)
    "ct_threshold": "threshold_ct",      # P-02: per-run detection threshold (else CT_MAX)
    "detection": "detection_status",     # P-05/P-03: the lab's detected / not detected flag (cross-checked with Ct)
    "result_status": "result_status", "patient": "patient_id", "age": "age",
    "fever": "fever", "headache": "headache", "neck": "neck_stiffness", "appearance": "csf_appearance",
}

# ---------------- schema gate (engine/load.py) ----------------
REQUIRED = {   # pipeline cannot run without these (logical names)
    "targets": ["t_code"], "runs": ["run", "date"], "controls": ["run", "ctrl_type", "t_code", "ct", "well"],
    "tests": ["test", "run", "sample", "well", "hood"], "ct": ["test", "t_code", "ct"],
    "samples": ["sample"], "csf": ["sample"], "log": [],
}
RECOMMENDED = {  # pipeline runs, but some evidence axes / factors are lost
    "targets": ["t_kind", "t_panel"], "runs": ["operator", "cycler", "kit_lot", "ext_lot", "declared"],
    "controls": ["ctrl_hood"], "tests": ["retest_of"], "samples": ["family", "dept", "immuno", "abx"],
    "csf": ["wbc", "protein", "glucose", "gram", "culture"], "log": ["log_date"],
}
TYPES = {"date": "date", "log_date": "date", "ct": "numeric", "wbc": "numeric", "protein": "numeric",
         "glucose": "numeric", "well": "well"}
KEYS = {"runs": ["run"], "tests": ["test"], "samples": ["sample"], "csf": ["sample"], "ct": ["test", "t_code"]}
JOINS = [  # (child file, child col, parent file, parent col) : every child value must exist in parent
    ("tests", "run", "runs", "run"), ("controls", "run", "runs", "run"), ("ct", "test", "tests", "test"),
    ("tests", "sample", "samples", "sample"), ("samples", "sample", "csf", "sample"),
    ("ct", "t_code", "targets", "t_code"), ("controls", "t_code", "targets", "t_code"),
]

# ---------------- value vocabularies (words, not identifiers) ----------------
YES_WORDS = ("yes", "oui", "true", "1", "y", "o")
GRAM_NEG_WORDS = ("aucun", "none", "no ", "non réalisé", "non realise", "not done", "nan")
CULTURE_NEG_WORDS = ("nég", "neg", "stérile", "steril", "cours", "pending", "nan", "non")
# target kind (P-01): read from the type column first; these words are only a fallback on type/panel/code text
IC_WORDS = ("internal", "control", "interne", "contrôle")       # + a code that is exactly "IC"
VIRUS_WORDS = ("vir", "v1", "v2")                               # Allplex V1/V2 = viral panels (brief §01)
REFERENCE_FILE = "reference/targets_reference.csv"   # optional species knowledge (kind, Gram); no target names in code
# Gram stain text -> sign and shape (tokens, any language used in the data)
GRAM_POS_TOKENS = ("positif", "positive", "positifs", "gp", "gpc", "gpb", "gram+")
GRAM_NEGSIGN_TOKENS = ("négatif", "negatif", "negative", "négatifs", "gn", "gnc", "gnb", "gnd", "gram-")
GRAM_COCCI_WORDS = ("cocc", "coque", "diplo", "gpc", "gnc", "gnd")
GRAM_BACILLI_WORDS = ("bacil", "bâtonnet", "batonnet", "rod", "gpb", "gnb")
BACTERIA_WORDS = ("bact", "-b", "mb")
CP_WORDS, CN_WORDS = ("CP", "POS"), ("CN", "NEG")               # P-03 control_type values
NOT_DETECTED_WORDS = ("non", "not", "neg", "nég", "absent")  # detection_status meaning 'not detected'
# declared run status (P-02) in any language -> VALID / INVALID; anything else = the lab left it undecided
DECLARED_INVALID_WORDS = ("invalid", "invalidé", "non conforme", "non-conforme", "rejet", "fail", "échec", "echec")
DECLARED_VALID_WORDS = ("valid", "validé", "conforme", "ok", "pass")

# ---------------- QC + verdict thresholds ----------------
CT_MAX = 45.0                 # lab rule from the brief: Ct <= 45 = detected
IC_K_MAD = 3.0                # our IC rule: late if > run median + k*MAD (justify in report)
IC_MAD_FLOOR = 0.5
SPLASH_DIST = 1.5             # SCRuB default leak distance (wells)
SPLASH_MIN_DELTA_CT = 3.0     # source must be clearly stronger
# Clinical reference thresholds (textbook adult CSF norms; state them as our rule in the report)
WBC_HIGH, PROTEIN_HIGH, GLUCOSE_LOW = 10, 0.45, 0.40
W = {"trace": .25, "splash": .20, "body": .35, "bench": .20}   # fingerprint weights
LOW_SUPPORT_FRAC = 0.4        # bench axis: a positive with < 40% of CSF signs is "low support"

# ---------------- suspect analysis (engine/stats.py) ----------------
UNEXPECTED_MAX_SIGNS = 1      # "unexpected positive": detected target with <= this many CSF signs
ALPHA = 0.05                  # significance level (one-sided enrichment tests); BH q-values also shown
SMALL_N = 5                   # a level with fewer tests (or expected count < 5) gets a small-n caveat
FACTOR_MAX_LEVELS = 15        # auto-discovered factor columns: at most this many distinct values
FACTOR_KEYS = ["hood", "operator", "cycler", "kit_lot", "ext_lot", "well", "dept", "panel"]  # always tried
FACTOR_EXCLUDE = ("id", "name", "nom", "result", "status", "statut", "date", "age", "ct", "comment")
DATE_BUCKET = "W"             # pandas period for the date factor: W = week
ATTENUATION = 0.5             # association "disappears" if stratified log-OR < 50% of the crude log-OR, i.e. B explains
                              # MORE THAN HALF of A's excess log-odds (adjusted OR below the geometric midpoint between 1
                              # and the crude OR). Our convention; stricter than the 10% change-in-estimate rule, which
                              # only asks "is there any confounding?". Same labels for 0.25 and 0.5 (tools/verify_ledger.py)

# ---------------- replay (engine/replay.py) ----------------
REPLAY_MIN_EVENTS = 3         # an alarm needs at least this many unexpected positives on the level
REPLAY_MIN_RATIO = 2.0        # ... a rate at least 2x the rest of the lab
REPLAY_ALPHA = 0.05           # ... and a one-sided Fisher p below this (past data only)
# brief §4: 'we would have raised the alarm on run N, X days before the contact tracing'. The contact-tracing date is read
# from the lab log (P-08) by these words (any language used in the data); it can also be entered by hand in the app.
CONTACT_TRACING_WORDS = ("contact tracing", "contact-tracing", "traçage", "tracage", "cas contact", "prophylax")

# ---------------- alternative input: ONE long table -> P-0x files (tools/import_long.py) ----------------
# e.g. the workshop workbook (sheet Donnees_PCR_longues). Left = our logical name, right = source column.
LONG_SHEET = "Donnees_PCR_longues"
LONG_DICT_SHEET = "Dictionnaire_PCR"
LONG = {
    "run": "Run_ID", "date": "Run_Date", "panel": "Panel", "operator": "Operator", "cycler": "Thermocycler",
    "kit_lot": "Kit_Lot", "ext_lot": "Extraction_Lot", "declared": "Declared_Run_Status", "ct_threshold": "Threshold_Ct",
    "sample": "Sample_ID", "patient": "Patient_ID", "ctrl_type": "Control_Type", "t_code": "Target", "well": "Well",
    "ct": "Ct", "detection": "Detection_Status", "reported": "Reported_Result", "result_status": "Result_Status",
    "hood": "Addition_Hood", "ctrl_hood": "CN_Hood", "age": "Age_years", "dept": "Department", "fever": "Fever",
    "headache": "Headache", "neck": "Neck_stiffness", "immuno": "Immunosuppression", "abx": "Antibiotics_before_sampling",
    "appearance": "CSF_appearance", "wbc": "CSF_WBC_cells_uL", "protein": "CSF_protein_g_L", "glucose": "CSF_glucose_g_L",
    "gram": "Gram_stain", "culture": "Culture_result",
}
POSITIVE_REPORT_WORDS = ("positif", "positive", "detected", "détecté")   # reported result of a test = positive
