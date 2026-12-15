# SPDX-License-Identifier: MIT
"""Probe (validation half only; selects nothing). Mechanism check for the truncation trade-off: does adding the
floor terms WITHOUT renormalizing (top-120 weights unchanged, extra terms scaled by the venue's top-120 norm)
keep the gain on queries whose specific terms are cut and remove the loss on the others?"""
import sys
src = open(__file__.replace("floor_norm_probe.py", "truncation_run.py")).read()
exec(src[:src.index("res = {")])
ship = built("titles", spec("titles"))[0]
wide = built("titles", spec("titles", top_k=500))[0]


def no_renorm(other):
    """Venue vectors: shipped top-120 weights as they are, plus the other build's extra terms on the same scale."""
    out = {"query_weight": dict(other["query_weight"]), "phrase": other["phrase"], "venues": {}}
    for k, terms in other["venues"].items():
        base_t = ship["venues"].get(k, {})
        t0 = next(iter(base_t), None)
        f = base_t[t0] / terms[t0] if t0 and t0 in terms and terms[t0] else 1.0
        out["venues"][k] = {**{t: w * f for t, w in terms.items() if t not in base_t}, **base_t}
    return out


share = []
for k, text in val:
    q = C._query(text, wide, wide["phrase"]); tot = sum(q.values()) or 1.0
    cut = set(wide["venues"].get(k, {})) - set(ship["venues"].get(k, {}))
    share.append(sum(w for t, w in q.items() if t in cut) / tot)
share = np.array(share)
kw = normalized("keywords", spec("keywords"), "val", val); ax = normalized("arxiv", spec("arxiv"), "val", val)


def run(ch):
    M = np.zeros((len(val), NV))
    for i, (_, text) in enumerate(val):
        sc = C.channel_scores(text, ch, ch["phrase"]); top = max(sc.values(), default=0.0)
        if top > 0:
            for k, v in sc.items(): M[i, IDX[k]] = v / top
    C._INDEX.clear()
    return M + C.WEIGHTS["keywords"] * kw + C.WEIGHTS["arxiv"] * ax


def probe(ch):
    out = np.zeros(NV)
    for name, c in (("titles", ch), ("keywords", built("keywords", spec("keywords"))[0]), ("arxiv", built("arxiv", spec("arxiv"))[0])):
        sc = C.channel_scores(PROBE, c, c["phrase"]); top = max(sc.values(), default=0.0)
        for k, v in sc.items(): out[IDX[k]] += C.WEIGHTS[name] * v / top
    C._INDEX.clear()
    order = [VENUES[j] for j in sorted(range(NV), key=lambda j: (-out[j], VENUES[j]))]
    return order[:5], {k: order.index(k) + 1 for k in ("isit", "icdm", "pakdd", "dasfaa", "kdd", "adma")}


variants = {"shipped": ship,
            "floor lift 5 papers 3, renormalized": built("titles", spec("titles", floor_lift=5, floor_papers=3))[0],
            "floor lift 5 papers 3, not renormalized": no_renorm(built("titles", spec("titles", floor_lift=5, floor_papers=3))[0]),
            "top 300, renormalized": built("titles", spec("titles", top_k=300))[0],
            "top 300, not renormalized": no_renorm(built("titles", spec("titles", top_k=300))[0])}
for name, ch in variants.items():
    r = ranks(run(ch), val)
    sub = {f">={th}": round(mrr(r[share >= th]), 4) for th in (0.1, 0.2)}
    print(f"{name}: validation MRR {mrr(r):.4f} r@10 {np.mean(r <= 10):.4f}; share<0.05 {mrr(r[share < 0.05]):.4f}", sub, "probe", probe(ch), flush=True)
