# SPDX-License-Identifier: MIT
"""Assemble evaluation/truncation-<stamp>.json from the study's saved outputs (no number typed by hand).

Usage: truncation_report.py <runs folder> <final result json> <same-dump top-120 build> <out json> <dblp.xml.gz>
Reads: the final run's result and run_meta.json, the pinned-baseline validation rerun, the three probe logs,
data/venue_channels.json as committed (git HEAD) and as rebuilt, and a rebuild with the previous titles cut
from the same DBLP dump. Paths in the output are relative; commands keep only file names."""
import hashlib, json, os, re, subprocess, sys
from datetime import datetime, timezone
HERE = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.abspath(os.path.join(HERE, "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "scripts"))
from conftracker import channels as C
runs, final_path, prev_build, out, dump = sys.argv[1:6]


def run(label):
    d = sorted(x for x in os.listdir(runs) if x.endswith("-" + label))[-1]
    meta = json.load(open(os.path.join(runs, d, "run_meta.json")))
    log = open(os.path.join(runs, d, "log.txt")).read()
    meta["command"] = [os.path.basename(a) if os.sep in a else a for a in meta["command"]]
    keep = {k: meta[k] for k in ("kind", "command", "started", "ended", "exit_code", "python", "machine")}
    keep["code_sha256"] = {k: v for k, v in meta["code_sha256"].items() if k.startswith(("truncation", "harness", "coord", "floor", "extract", "train"))}
    return keep, log


final = json.load(open(final_path))
prov = {}
for label in ("extract-papers-dec-dump-v2", "train-profiles-dec-dump-v2", "truncation-final", "truncation-validation-pinned-baseline",
              "truncation-probe-decompose", "truncation-subset-probe", "coordination-factor-probe", "floor-renormalization-probe"):
    prov[label], _ = run(label)
logs = {k: run(k)[1] for k in ("truncation-probe-decompose", "truncation-subset-probe", "coordination-factor-probe", "floor-renormalization-probe")}

num = r"([0-9.]+)"
subset = {}
for line in logs["truncation-subset-probe"].splitlines():
    m = re.match(r"share (>=|<) ([0-9.]+): (\d+) queries.*?(\{.*\})", line)
    if m: subset[f"share {m[1]} {m[2]}"] = {"queries": int(m[3]), "validation_mrr": eval(m[4])}
    m = re.match(r"queries \d+ share of query weight on terms cut at the true venue: median ([0-9.]+) p90 ([0-9.]+)", line)
    if m: subset["share_median"], subset["share_p90"] = float(m[1]), float(m[2])
coord = {}
for line in logs["coordination-factor-probe"].splitlines():
    m = re.match(r"g=([0-9.]+): validation MRR ([0-9.]+) r@10 ([0-9.]+) title-query MRR ([0-9.]+); probe top8 (\[.*?\]) (\{.*\})", line)
    if m: coord[f"g={m[1]}"] = {"validation_mrr": float(m[2]), "r@10": float(m[3]), "titles_mrr": float(m[4]), "probe_top8": eval(m[5]), "probe_rank": eval(m[6])}
renorm = {}
for line in logs["floor-renormalization-probe"].splitlines():
    m = re.match(r"(.+?): validation MRR ([0-9.]+) r@10 ([0-9.]+); share<0.05 ([0-9.]+) (\{.*?\}) probe \((\[.*?\]), (\{.*\})\)", line)
    if m: renorm[m[1]] = {"validation_mrr": float(m[2]), "r@10": float(m[3]), "mrr_share_below_0.05": float(m[4]), "mrr_by_share": eval(m[5]), "probe_rank": eval(m[7])}
margin = re.search(r"unrounded validation MRR: shipped ([0-9.]+) titles top 160 ([0-9.]+) gain ([0-9.e-]+)", logs["truncation-probe-decompose"])

PROBE = ("Mining high-utility sequential patterns from large transaction databases. We propose a pattern-growth "
         "algorithm with tighter utility upper bounds for pruning, evaluated on real-world datasets.\n"
         "A tighter utility upper bound\nAn efficient pattern-growth mining algorithm")
WATCH = ("isit", "icalp", "cocoon", "icdm", "pakdd", "dasfaa", "kdd", "adma", "dexa", "edbt")


def published(blob):
    data = json.loads(blob); sc = C.fused_scores(PROBE, data); C._INDEX.clear()
    order = sorted(sc, key=lambda k: (-sc[k], k))
    return {"bytes": len(blob), "gzip_bytes": len(__import__("gzip").compress(blob, 9, mtime=0)), "sha256": hashlib.sha256(blob).hexdigest(),
            "titles_top_k": data["channels"]["titles"]["top_k"], "probe_top8": order[:8],
            "probe_rank": {k: order.index(k) + 1 if k in sc else None for k in WATCH}}


head = subprocess.run(["git", "-C", ROOT, "show", "HEAD:data/venue_channels.json"], capture_output=True, check=True).stdout
files = {"committed (HEAD, December 5 DBLP release, titles top 120)": published(head),
         "same December 14 dump, titles top 120": published(open(prev_build, "rb").read()),
         "rebuilt (December 14 dump, titles top 160)": published(open(os.path.join(ROOT, "data", "venue_channels.json"), "rb").read())}

T = final["test"]; ch = final["chosen"]; sh = T["shipped"]; ct = T[ch]
lo, hi = subset["share >= 0.2"], subset["share < 0.05"]
f0 = files["same December 14 dump, titles top 120"]; f1 = files["rebuilt (December 14 dump, titles top 160)"]
notes = [
    f"Reproduction: {final['venues']} venues and {sum(final['queries'][k] for k in ('validation', 'test'))} queries "
    "(original channel study: 324 and 4,806); the December DBLP dump adds series and the area map comes from "
    "data/conferences.json plus the channel counts folder instead of the ccfddl archive. Shipped-setting validation MRR "
    f"{final['validation']['shipped']['mrr']} (original study 0.3157).",
    f"The chosen setting ({ch}) passed the pre-registered rule on validation (gain {float(margin[3]):.5f} >= 0.002) and the "
    f"title-query guard on test, so it is published. On the test half its MRR change is {ct['delta_mrr_ci'][0]} "
    f"(95% CI {ct['delta_mrr_ci'][1]}) and its recall@10 change {ct['delta_r@10_ci'][0]} (95% CI {ct['delta_r@10_ci'][1]}): "
    "the validation MRR gain did not replicate; the recall@10 gain did.",
    f"No candidate moves ISIT from first place on the high-utility probe. Truncation helps the queries it can act on and costs "
    f"the others: on validation queries with at least 20% of their weight on terms cut at the true venue "
    f"({lo['queries']} queries) MRR goes from {lo['validation_mrr']['shipped']} to {lo['validation_mrr']['A titles top 300, arxiv top 120']} "
    f"with titles top 300, while on queries with under 5% ({hi['queries']}) it goes from {hi['validation_mrr']['shipped']} to "
    f"{hi['validation_mrr']['A titles top 300, arxiv top 120']}; the loss is not from renormalization (adding the terms without "
    "renormalizing loses more), so it comes from competing venues gaining matching terms.",
    "In the probe, ISIT leads the titles and arXiv channels through the terms 'upper bound', 'bound' and 'upper', which "
    "describe the method, not the topic; a coordination factor (rewarding venues that match more of the query) did not "
    "remove ISIT and lowered validation MRR.",
    f"File size: {f0['bytes']} bytes ({f0['gzip_bytes']} gzip) with titles top 120, {f1['bytes']} bytes ({f1['gzip_bytes']} gzip) "
    "with top 160, same dump. Schema unchanged: only the titles top_k value differs.",
    "data/venue_profiles.json (title profiles, used when the channel file does not load) keeps its top 120; not part of this study.",
    "The keywords channel and the counts' collection rule (sample of 200 papers, terms in at least 3) were not changed: "
    "that needs a new OpenAlex and arXiv collection.",
    "truncation_run.py was edited after the final run to pin its baseline settings (channels.CHANNELS now holds top 160); "
    "the rerun of the validation half with the pinned driver gave identical validation rows, choice and probe.",
]
res = {
    "kind": "data property: paper-to-venue ranking accuracy on held-out 2025 abstracts (machine independent)",
    "written": datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
    "question": "Does keeping more, or more specific, terms per venue in the cosine channels improve ranking?",
    "design": "pre-registered in evaluation/channel-study/truncation-preregistration.md; candidates scored with "
              "scripts/conftracker/channels.py; settings chosen on the even half of the queries, odd half read once; "
              "profiles and counts 2020-2024, queries 2025 abstracts (Semantic Scholar, Crossref; not published)",
    "inputs": {"dblp_dump_sha256": hashlib.sha256(open(dump, "rb").read()).hexdigest(), "venues": final["venues"], "queries": final["queries"],
               "parity_with_fused_scores_rank_disagreements_of_300": final["parity_disagreements_of_300"]},
    "validation": final["validation"],
    "chosen": final["chosen"], "family_best": final["family_best"],
    "validation_margin_unrounded": {"shipped": float(margin[1]), "chosen": float(margin[2]), "gain": float(margin[3]), "required": 0.002},
    "test_half": final["test"], "published_setting": final["publish"],
    "probe_high_utility_study_build": final["probe_high_utility"],
    "published_files": files,
    "probes_validation_only": {
        "where_truncation_can_act": {"definition": "share of a query's titles-channel weight on terms its true venue holds only "
                                     "beyond the shipped top 120 (within its top 500); oracle subsets, descriptive only", **subset},
        "coordination_factor": {"definition": "channel score x (matched query weight / total query weight)^g, shipped channels", **coord},
        "renormalization": {"definition": "extra terms added with the venue's top-120 weights unchanged (not renormalized) vs renormalized", **renorm}},
    "notes": notes,
    "provenance": prov,
}
open(out, "w").write(json.dumps(res, indent=1, ensure_ascii=False) + "\n")
print("wrote", os.path.basename(out))
