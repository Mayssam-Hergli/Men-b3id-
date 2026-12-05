"""Tamper-evident seal: SHA-256 of every input file and every verdict row -> Merkle root."""
import hashlib, json
def _h(b): return hashlib.sha256(b).hexdigest()
def merkle(leaves):
    lvl = leaves[:] or [_h(b"")]
    while len(lvl) > 1:
        if len(lvl) % 2: lvl.append(lvl[-1])
        lvl = [_h((lvl[i] + lvl[i+1]).encode()) for i in range(0, len(lvl), 2)]
    return lvl[0]
def seal(paths, verdicts_df):
    files = {p: _h(open(p, "rb").read()) for p in paths}
    rows = [_h(json.dumps(r, sort_keys=True, default=str).encode()) for r in verdicts_df.to_dict("records")]
    return {"files": files, "n_verdicts": len(rows), "merkle_root": merkle(list(files.values()) + rows)}
