# SPDX-License-Identifier: MIT
"""Probe (validation half only; selects nothing): can truncation act? For each query, the share of its titles-channel
query weight carried by terms the true venue holds only beyond the shipped top 120 (in its top 500). MRR of the
shipped and candidate settings on queries where that share is at least 0.05, 0.10, 0.20."""
import sys
src = open(__file__.replace("truncation_subset_probe.py", "truncation_run.py")).read()
exec(src[:src.index("res = {")])
wide = built("titles", spec("titles", top_k=500))[0]; ship = built("titles", spec("titles"))[0]
share = []
for k, text in val:
    q = C._query(text, wide, wide["phrase"]); tot = sum(q.values()) or 1.0
    cut = set(wide["venues"].get(k, {})) - set(ship["venues"].get(k, {}))
    share.append(sum(w for t, w in q.items() if t in cut) / tot)
share = np.array(share)
print("queries", len(val), "share of query weight on terms cut at the true venue: median", round(float(np.median(share)), 4),
      "p90", round(float(np.quantile(share, .9)), 4), flush=True)
names = ["shipped", "A titles top 160, arxiv top 120", "A titles top 300, arxiv top 120", "B floor lift 5, papers 3", "C select idf^1.5, top 200"]
R = {n: ranks(fused(CANDS[n][1], "val", val), val) for n in names}
for th in (0.05, 0.10, 0.20):
    ix = share >= th
    print(f"share >= {th}: {int(ix.sum())} queries ({ix.mean():.1%});", {n: round(mrr(R[n][ix]), 4) for n in names}, flush=True)
ix = share < 0.05
print(f"share < 0.05: {int(ix.sum())} queries;", {n: round(mrr(R[n][ix]), 4) for n in names})
