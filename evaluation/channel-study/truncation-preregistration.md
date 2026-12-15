# Venue vector truncation study (pre-registration, written 2026-12-15 before any candidate was scored)

## Question

The titles and arXiv channels keep the top 120 terms of each venue (weight = paper share x idf).
Specific terms of narrow topics fall below that cut at broad venues: for a high-utility sequential
pattern mining abstract, "high_utility", "utility_itemset" and "itemset_mining" survive only at ADMA,
so generic query terms ("upper_bound", "utility", "bound") decide the ranking and theory venues
(ISIT, ICALP, COCOON) come first. Does keeping more, or more specific, terms per venue improve
ranking on held-out abstracts without hurting title queries and without inflating the channel file?

## Data and split (unchanged from the channel study)

- Venue counts: DBLP titles 2020-2024 (all papers), OpenAlex keywords and arXiv terms 2020-2024
  (at most 200 papers per venue, terms seen in at least 3 papers, top 500). End year 2024.
- Queries: 2025 abstracts, at most 30 per venue (`harness.queries_abstract`). Even positions are
  the validation half, odd positions the test half. Titles as queries: 2025 DBLP titles
  (`harness.queries_title`), split the same way by position.
- Scoring: the repository module `scripts/conftracker/channels.py` (build_channel, fused_scores),
  fusion weights 1, 1, 0.25 and per-channel settings as shipped. Only the venue term selection of
  the cosine channels changes.

## Candidates

Shipped: titles top 120, arXiv top 120.

- A. Larger cut: titles top_k in {120, 160, 200, 300, 500} x arXiv top_k in {120, 250, 500}.
- B. Specific-term floor on titles (top 120 kept): also keep every term whose share at the venue is
  at least L times its share over all ranked venues (lift, raw paper counts) and that occurs in at
  least m of the venue's papers; L in {5, 10, 20, 40}, m in {2, 3, 5}.
- C. Selection by specificity on titles: rank terms by share x idf^e (weights stay share x idf),
  e in {1.5, 2, 3}, top_k in {120, 200}.

The keywords channel (BM25, no cut) and the counts' collection rule (sample of 200 papers, at least
3 papers per term) are not changed here: changing the sample rule needs a new OpenAlex and arXiv
collection.

## Selection rule (validation half only)

1. Size: the published file, built with the candidate's settings, must stay at or below 5.5 MB
   (1.5 x the current 3.67 MB). Size is measured on the study build (same venues, same code).
2. Guard: MRR of the even half of title queries must not be lower than the shipped setting's by more
   than 0.005.
3. Among candidates passing 1 and 2, choose the highest validation MRR; candidates within 0.001 of
   that MRR are treated as tied and the smallest file wins.
4. If no candidate beats the shipped setting on validation MRR by at least 0.002, keep the shipped
   setting.

## Test (read once)

For the shipped setting, the chosen setting and the best candidate of each family A, B, C on
validation: test-half MRR, recall@5, recall@10, paired bootstrap 95% CI (2,000 resamples, seed 7) of
the MRR difference to the shipped setting, queries better and worse, and title-query MRR on the odd
half with its CI. The chosen setting is published only if its test title-query MRR is not lower than
the shipped setting's by more than 0.005.

## Probe (not a selection criterion)

The high-utility sequential pattern mining abstract already used by `rank_run.py` (written for the
probe, not taken from any paper): top 8 and the ranks of ISIT, ICALP, COCOON, ICDM, PAKDD, DASFAA, KDD,
ADMA, DEXA, EDBT, for the shipped and the chosen setting.
