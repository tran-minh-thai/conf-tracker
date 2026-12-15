# SPDX-License-Identifier: MIT
"""Probe for the truncation study: unrounded validation MRR of the shipped and chosen settings (the rule's
0.002 margin), and the high-utility probe decomposed by channel and term. Validation half only."""
import json, sys
src = open(__file__.replace("truncation_probe.py", "truncation_run.py")).read()
exec(src[:src.index("res = {")])
r0 = mrr(ranks(fused(CANDS["shipped"][1], "val", val), val))
r1 = mrr(ranks(fused(CANDS["A titles top 160, arxiv top 120"][1], "val", val), val))
print("unrounded validation MRR: shipped", r0, "titles top 160", r1, "gain", r1 - r0, "meets 0.002:", r1 >= r0 + MIN_GAIN)
for label in ("shipped", "A titles top 160, arxiv top 120", "B floor lift 5, papers 3"):
    cfg = CANDS[label][1]
    print("==", label)
    for name in C.ORDER:
        ch = built(name, cfg[name])[0]
        q = C._query(PROBE, ch, ch["phrase"]); sc = C.channel_scores(PROBE, ch, ch["phrase"]); top = max(sc.values())
        order = sorted(sc, key=lambda k: (-sc[k], k))
        held = sorted(k for k, t in ch["venues"].items() if any(x in t for x in ("high_utility", "utility_itemset", "itemset_mining", "utility_mining", "utility_pattern")))
        print(f" {name}: top {order[:5]}; venues holding utility-mining terms {held}")
        for v in ("isit", "pakdd", "icdm", "kdd", "adma"):
            terms = ch["venues"].get(v, {})
            contrib = sorted(((t, w * terms[t] / top) for t, w in q.items() if t in terms), key=lambda x: -x[1])
            print(f"   {v}: norm score {sc.get(v, 0) / top:.3f} rank {order.index(v) + 1 if v in sc else None}; top terms",
                  [(t, round(x, 3)) for t, x in contrib[:5]])
        print("   query weights", sorted(((t, round(w, 2)) for t, w in q.items()), key=lambda x: -x[1])[:10])
    C._INDEX.clear()
