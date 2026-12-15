# SPDX-License-Identifier: MIT
"""Venue vector truncation study (truncation-preregistration.md).

Usage: truncation_run.py <out.json> [--validation-only]
Scores candidates for the venue term selection of the cosine channels with the repository module
(scripts/conftracker/channels.py), chooses one on the validation half by the pre-registered rule, then
reads the test half once (skipped with --validation-only). Inputs: aggregated counts and in-memory
queries; the output holds metrics only. Working data folder: CHANNEL_STUDY_DATA (see harness.py)."""
import json, os, sys
from collections import Counter, defaultdict
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "scripts")); sys.path.insert(0, HERE)
from conftracker import channels as C
from conftracker import profiles as P
from harness import S, load_train, queries_abstract, queries_title

CNT = os.path.expanduser("~/data-local/conf-tracker-eval/counts")
END = 2024
SIZE_CAP = 5_500_000
GUARD = 0.005
TIE = 0.001
MIN_GAIN = 0.002
PROBE = ("Mining high-utility sequential patterns from large transaction databases. We propose a pattern-growth "
         "algorithm with tighter utility upper bounds for pruning, evaluated on real-world datasets.\n"
         "A tighter utility upper bound\nAn efficient pattern-growth mining algorithm")
PROBE_VENUES = ("isit", "icalp", "cocoon", "icdm", "pakdd", "dasfaa", "kdd", "adma", "dexa", "edbt")
SHIPPED_FILE = os.path.join(HERE, "..", "..", "data", "venue_channels.json")

base = load_train(); VENUES = sorted(base["profiles"]); NV = len(VENUES); IDX = {k: i for i, k in enumerate(VENUES)}
papers = json.load(open(f"{S}/papers.json"))


def counts():
    """{channel: {venue: (n_papers, {term: {year: papers}})}}, as rank_study.channel_counts (T, K, A1)."""
    tc = defaultdict(lambda: defaultdict(Counter)); tn = Counter()
    for k, y, t, _ in papers["rows"]:
        if 2020 <= y <= END and k in base["profiles"]:
            tn[k] += 1
            for term in set(P.tokens(t)): tc[k][term][str(y)] += 1
    out = {"titles": {k: (tn[k], {t: dict(c) for t, c in tc[k].items() if sum(c.values()) >= 2}) for k in VENUES}}
    for name, v in (("keywords", "kw"), ("arxiv", "arxiv")):
        out[name] = {}
        for k in VENUES:
            f = os.path.join(CNT, k + ".json")
            if os.path.exists(f):
                x = json.load(open(f))["variants"][v]
                if x["n"] >= 20: out[name][k] = (x["n"], x["terms"])
    return out


CNTS = counts()


# The settings shipped when the study was registered (titles and arXiv top 120); pinned so that later changes
# to channels.CHANNELS do not change what "shipped" means here.
STUDY_BASE = {"titles": {"method": "cosine", "recency": 0.85, "phrase": 1.0, "top_k": 120},
              "keywords": {"method": "bm25", "k1": 2.0, "b": 1.0, "recency": 0.7, "phrase": 1.5},
              "arxiv": {"method": "cosine", "recency": 0.85, "phrase": 1.0, "top_k": 120}}


def spec(name, **kw):
    return {**STUDY_BASE[name], **kw}


_BUILT = {}
def built(name, sp):
    key = (name, json.dumps(sp, sort_keys=True))
    if key not in _BUILT:
        b = C.build_channel(CNTS[name], sp, NV, END, drop_withheld=False)
        b["phrase"] = sp["phrase"]
        _BUILT[key] = (b, len(json.dumps({**sp, **{x: b[x] for x in ("query_weight", "venues")}},
                                         ensure_ascii=False, separators=(",", ":"))))
    return _BUILT[key]


_NORM = {}
def normalized(name, sp, qset, qs):
    """Per-query channel scores divided by the query's best score, as a matrix (venues by IDX)."""
    key = (name, json.dumps(sp, sort_keys=True), qset)
    if key not in _NORM:
        ch = built(name, sp)[0]
        M = np.zeros((len(qs), NV))
        for i, (_, text) in enumerate(qs):
            sc = C.channel_scores(text, ch, ch["phrase"])
            top = max(sc.values(), default=0.0)
            if top > 0:
                for k, v in sc.items(): M[i, IDX[k]] = v / top
        _NORM[key] = M
        C._INDEX.clear()
    return _NORM[key]


def fused(cfg, qset, qs):
    """Same arithmetic as channels.fused_scores: out += weight * v / top, channels in ORDER."""
    out = np.zeros((len(qs), NV))
    for name in C.ORDER:
        w = C.WEIGHTS[name]
        if w: out += w * normalized(name, cfg[name], qset, qs)
    return out


def ranks(M, qs):
    tr = np.array([IDX[k] for k, _ in qs]); st = M[np.arange(len(qs)), tr][:, None]
    r = 1 + (M > st).sum(1) + ((M == st) & (np.arange(NV)[None, :] < tr[:, None])).sum(1)
    r[st[:, 0] <= 0] = NV
    return r


mrr = lambda r: float(np.mean(1.0 / r))


def boot(a, b, n=2000):
    d = 1.0 / b - 1.0 / a; rng = np.random.default_rng(7); m = len(d)
    ms = np.sort([d[rng.integers(0, m, m)].mean() for _ in range(n)])
    return round(float(d.mean()), 4), [round(float(ms[int(.025 * n)]), 4), round(float(ms[int(.975 * n)]), 4)]


def size(cfg):
    return sum(built(n, cfg[n])[1] for n in C.ORDER)


def cfg_of(titles=None, arxiv=None):
    return {"titles": spec("titles", **(titles or {})), "keywords": spec("keywords"), "arxiv": spec("arxiv", **(arxiv or {}))}


CANDS = {"shipped": ("-", cfg_of())}
for tk in (120, 160, 200, 300, 500):
    for ak in (120, 250, 500):
        if (tk, ak) != (120, 120): CANDS[f"A titles top {tk}, arxiv top {ak}"] = ("A", cfg_of({"top_k": tk}, {"top_k": ak}))
for L in (5, 10, 20, 40):
    for m in (2, 3, 5):
        CANDS[f"B floor lift {L}, papers {m}"] = ("B", cfg_of({"floor_lift": L, "floor_papers": m}))
for e in (1.5, 2, 3):
    for tk in (120, 200):
        CANDS[f"C select idf^{e}, top {tk}"] = ("C", cfg_of({"select_exp": e, "top_k": tk}))

qa = [(k, a) for k, a, _ in queries_abstract() if k in base["profiles"]]
val, test = qa[0::2], qa[1::2]
qt = [(k, t) for k, t, _ in queries_title() if k in base["profiles"]]
tval, ttest = qt[0::2], qt[1::2]
print("venues", NV, "queries", len(qa), "validation", len(val), "test", len(test), "title queries", len(qt), flush=True)

# parity: the matrix fusion must give the module's fused_scores ranks
data = {"fusion": {"order": C.ORDER, "weights": C.WEIGHTS}, "channels": {n: built(n, CANDS["shipped"][1][n])[0] for n in C.ORDER}}
Mv0 = fused(CANDS["shipped"][1], "val", val); rv0 = ranks(Mv0, val)
dis = 0
for i, (k, text) in enumerate(val[:300]):
    sc = C.fused_scores(text, data); s = sc.get(k, 0.0)
    r = NV if s <= 0 else 1 + sum(1 for x, v in sc.items() if v > s or (v == s and x < k))
    dis += int(r != rv0[i])
C._INDEX.clear()
print("parity with channels.fused_scores on 300 validation queries: rank disagreements", dis, flush=True)

res = {"venues": NV, "queries": {"validation": len(val), "test": len(test), "titles_validation": len(tval), "titles_test": len(ttest)},
       "parity_disagreements_of_300": dis, "header_bytes": None, "validation": {}}
shipped_bytes = os.path.getsize(SHIPPED_FILE)
sh = json.load(open(SHIPPED_FILE))
res["header_bytes"] = shipped_bytes - sum(len(json.dumps(c, ensure_ascii=False, separators=(",", ":"))) for c in sh["channels"].values())
base_v = mrr(rv0); base_tv = mrr(ranks(fused(CANDS["shipped"][1], "tval", tval), tval))
for name, (fam, cfg) in CANDS.items():
    rv = rv0 if name == "shipped" else ranks(fused(cfg, "val", val), val)
    tv = base_tv if name == "shipped" else mrr(ranks(fused(cfg, "tval", tval), tval))
    b = size(cfg) + res["header_bytes"]
    res["validation"][name] = {"family": fam, "mrr": round(mrr(rv), 4), "r@10": round(float(np.mean(rv <= 10)), 4),
                               "titles_mrr": round(tv, 4), "file_bytes_est": b,
                               "passes": bool(b <= SIZE_CAP and tv >= base_tv - GUARD)}
    print(name, res["validation"][name], flush=True)
    keep = {(n, json.dumps(CANDS["shipped"][1][n], sort_keys=True)) for n in C.ORDER}  # only the shipped setting stays cached
    for key in [k for k in _NORM if k[:2] not in keep]: del _NORM[key]
    for key in [k for k in _BUILT if k not in keep]: del _BUILT[key]

V = res["validation"]
ok = {n: v for n, v in V.items() if v["passes"]}
best = max(v["mrr"] for v in ok.values())
tied = [n for n, v in ok.items() if v["mrr"] >= best - TIE]
chosen = min(tied, key=lambda n: (V[n]["file_bytes_est"], -V[n]["mrr"], n))
if V[chosen]["mrr"] < V["shipped"]["mrr"] + MIN_GAIN: chosen = "shipped"
fam_best = {f: max((n for n in ok if V[n]["family"] == f), key=lambda n: (V[n]["mrr"], -V[n]["file_bytes_est"]), default=None) for f in "ABC"}
res["chosen"] = chosen; res["family_best"] = fam_best
print("chosen", chosen, "family best", fam_best, flush=True)


def probe(cfg):
    out = np.zeros(NV)
    for name in C.ORDER:
        ch = built(name, cfg[name])[0]; sc = C.channel_scores(PROBE, ch, ch["phrase"]); top = max(sc.values(), default=0.0)
        if top > 0 and C.WEIGHTS[name]:
            for k, v in sc.items(): out[IDX[k]] += C.WEIGHTS[name] * v / top
    order = [VENUES[j] for j in sorted(range(NV), key=lambda j: (-out[j], VENUES[j]))]
    return {"top8": order[:8], "rank": {k: order.index(k) + 1 for k in PROBE_VENUES if k in IDX}}


report_names = ["shipped"] + sorted({chosen, *[n for n in fam_best.values() if n]} - {"shipped"})
res["probe_high_utility"] = {n: probe(CANDS[n][1]) for n in report_names}
print("probe", json.dumps(res["probe_high_utility"]), flush=True)
if "--validation-only" in sys.argv:
    json.dump(res, open(sys.argv[1], "w"), indent=1); print("validation only: test half not read"); sys.exit(0)

rt0 = ranks(fused(CANDS["shipped"][1], "test", test), test); rq0 = ranks(fused(CANDS["shipped"][1], "ttest", ttest), ttest)
res["test"] = {}
for n in report_names:
    cfg = CANDS[n][1]
    rt = rt0 if n == "shipped" else ranks(fused(cfg, "test", test), test)
    rq = rq0 if n == "shipped" else ranks(fused(cfg, "ttest", ttest), ttest)
    res["test"][n] = {"mrr": round(mrr(rt), 4), "r@5": round(float(np.mean(rt <= 5)), 4), "r@10": round(float(np.mean(rt <= 10)), 4),
                      "delta_mrr_ci": boot(rt0, rt), "delta_r@10_ci": None, "better": int((rt < rt0).sum()), "worse": int((rt > rt0).sum()),
                      "titles_mrr": round(mrr(rq), 4), "titles_delta_ci": boot(rq0, rq)}
    rng = np.random.default_rng(7); h0 = (rt0 <= 10).astype(float); h1 = (rt <= 10).astype(float); m = len(h0)
    bs = np.sort([(h1 - h0)[rng.integers(0, m, m)].mean() for _ in range(2000)])
    res["test"][n]["delta_r@10_ci"] = [round(float((h1 - h0).mean()), 4), [round(float(bs[50]), 4), round(float(bs[1949]), 4)]]
    rng = np.random.default_rng(7)
    def ci_abs(r):
        vals = np.sort([mrr(r[rng.integers(0, len(r), len(r))]) for _ in range(2000)])
        return [round(float(vals[50]), 4), round(float(vals[1949]), 4)]
    res["test"][n]["mrr_ci"] = ci_abs(rt)
    rng = np.random.default_rng(7); hv = (rt <= 10).astype(float)
    hs = np.sort([hv[rng.integers(0, len(hv), len(hv))].mean() for _ in range(2000)])
    res["test"][n]["r@10_ci"] = [round(float(hs[50]), 4), round(float(hs[1949]), 4)]
    print("test", n, res["test"][n], flush=True)
res["publish"] = chosen if chosen == "shipped" or res["test"][chosen]["titles_mrr"] >= res["test"]["shipped"]["titles_mrr"] - GUARD else "shipped"
print("publish", res["publish"])
json.dump(res, open(sys.argv[1], "w"), indent=1)
