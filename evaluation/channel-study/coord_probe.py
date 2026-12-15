# SPDX-License-Identifier: MIT
"""Probe (validation half only; decides whether a full study is worth running, selects nothing).
Coordination factor: each venue's channel score is multiplied by (matched query weight / total query weight)^g,
so a venue matching a few heavy generic terms ranks below one matching more of the query. Shipped channels."""
import json, sys
from collections import defaultdict
src = open(__file__.replace("coord_probe.py", "truncation_run.py")).read()
exec(src[:src.index("res = {")])
cfg = CANDS["shipped"][1]
chans = {n: built(n, cfg[n])[0] for n in C.ORDER}


def coord_matrix(qs, g):
    M = np.zeros((len(qs), NV))
    for name in C.ORDER:
        ch = chans[name]; inv = C._inverted(ch); w_ch = C.WEIGHTS[name]
        for i, (_, text) in enumerate(qs):
            q = C._query(text, ch, ch["phrase"]); tot = sum(q.values()) or 1.0
            sc = defaultdict(float); mw = defaultdict(float)
            for t, w in q.items():
                for k, x in inv.get(t, ()):
                    sc[k] += w * x; mw[k] += w
            sc = {k: v * (mw[k] / tot) ** g for k, v in sc.items()}
            top = max(sc.values(), default=0.0)
            if top > 0:
                for k, v in sc.items(): M[i, IDX[k]] += w_ch * v / top
    return M


for g in (0.0, 0.5, 1.0, 2.0):
    rv = ranks(coord_matrix(val, g), val); rq = ranks(coord_matrix(tval, g), tval)
    P1 = coord_matrix([("isit", PROBE)], g)[0]
    order = [VENUES[j] for j in sorted(range(NV), key=lambda j: (-P1[j], VENUES[j]))]
    print(f"g={g}: validation MRR {mrr(rv):.4f} r@10 {np.mean(rv <= 10):.4f} title-query MRR {mrr(rq):.4f}; probe top8 {order[:8]}",
          {k: order.index(k) + 1 for k in PROBE_VENUES}, flush=True)
