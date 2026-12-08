# Results

Every number on this page is written by a script in this repo. Each section names the command that produced it. Do not edit generated sections by hand.

<!-- BEGIN split_audit_hadoop -->
## Split audit: hadoop

Command: `python scripts/split_audit.py --dataset hadoop`  
Generated: 2026-12-03

Sessions: dev 20, test 35. Sessions in both splits: **0**.

| Label | Split | Sessions |
|---|---|---|
| Disk full | dev | 3 |
| Disk full | test | 6 |
| Machine down | dev | 10 |
| Machine down | test | 18 |
| Network disconnection | dev | 3 |
| Network disconnection | test | 4 |
| Normal | dev | 4 |
| Normal | test | 7 |

Test sessions that duplicate some dev session:

| Label | Exact (masked messages, in order) | Same template sequence | Same template multiset |
|---|---|---|---|
| Disk full | 0 / 6 (0.0%) | 0 / 6 (0.0%) | 0 / 6 (0.0%) |
| Machine down | 0 / 18 (0.0%) | 0 / 18 (0.0%) | 0 / 18 (0.0%) |
| Network disconnection | 0 / 4 (0.0%) | 0 / 4 (0.0%) | 0 / 4 (0.0%) |
| Normal | 0 / 7 (0.0%) | 0 / 7 (0.0%) | 0 / 7 (0.0%) |

Lines by split: dev 226,654, test 167,656.
Test lines whose message matched no dev template: 901 / 167,656 (0.5%).

Cluster runs with jobs on both sides of the split: 7 of 7.

| Cluster run | Dev labels | Test labels |
|---|---|---|
| 1445062781478 | Machine down, Normal | Machine down, Normal |
| 1445076437777 | Machine down, Normal | Machine down, Normal |
| 1445087491445 | Machine down | Machine down, Normal |
| 1445094324383 | Machine down | Machine down |
| 1445144423722 | Network disconnection, Normal | Network disconnection |
| 1445175094696 | Network disconnection | Network disconnection, Normal |
| 1445182159119 | Disk full, Machine down | Disk full, Machine down, Normal |

Nearest dev job by template-set Jaccard: 16 / 35 (45.7%) test jobs have a nearest dev job with the same label; 19 of 35 have Jaccard >= 0.9.
<!-- END split_audit_hadoop -->

<!-- BEGIN split_audit_hdfs -->
## Split audit: hdfs

Command: `python scripts/split_audit.py --dataset hdfs`  
Generated: 2026-12-03

Sessions: dev 115,013, test 460,048. Sessions in both splits: **0**.

| Label | Split | Sessions |
|---|---|---|
| Anomaly | dev | 3,368 |
| Anomaly | test | 13,470 |
| Normal | dev | 111,645 |
| Normal | test | 446,578 |

Test sessions that duplicate some dev session:

| Label | Exact (masked messages, in order) | Same template sequence | Same template multiset |
|---|---|---|---|
| Anomaly | 8,173 / 13,470 (60.7%) | 9,713 / 13,470 (72.1%) | 13,113 / 13,470 (97.3%) |
| Normal | 397,540 / 446,578 (89.0%) | 432,950 / 446,578 (96.9%) | 446,449 / 446,578 (100.0%) |

Lines by split: dev 2,235,708, test 8,939,921.
Test lines whose message matched no dev template: 12 / 8,939,921 (0.0%).
<!-- END split_audit_hdfs -->

<!-- BEGIN corpus -->
## Knowledge corpus

Command: `python scripts/build_corpus.py`  
Generated: 2026-12-07

Source: apache/hadoop at commit `84f6d3953eb0c2d5ea5a099a94716822b65b3940` (537 markdown files under `src/site/` and 4 `*-default.xml` files), licence Apache-2.0. Changelogs: BUG FIXES rows only, 8 rows per passage, reporter/contributor names dropped. Release notes without text are skipped. Config: one passage per documented property in core/hdfs/yarn/mapred-default.xml (added 2026-12-07, after the first retrieval run on dev showed no passage explaining the failure modes; properties without a description are skipped).

| Kind | Passages | Median chars | Source files |
|---|---|---|---|
| doc | 4,976 | 835 | 201 |
| changelog | 2,703 | 746 | 165 |
| relnotes | 2,303 | 137 | 108 |
| config | 2,026 | 196 | 4 |
| **total** | **12,008** | | 478 |
<!-- END corpus -->

<!-- BEGIN retrieval_dev -->
## Retrieval ablation (dev)

Command: `python scripts/eval_retrieval.py --split dev`  
Generated: 2026-12-07

Split: **dev**, 16 failed jobs (Disk full 3, Machine down 10, Network disconnection 3). 359 (cause, passage) judgments; annotator: **Claude (claude-opus-5-5), LLM judge. NOT a human annotator.** Values: estimate [95% bootstrap CI over jobs, 1000 resamples, seed 42]. Pool depth 5 per mode; 85% of the top-10 results are judged, the rest count as not relevant, so MRR@10 is a lower bound. Small sample: treat differences between modes with overlapping CIs as not shown.

**relevant = grade 1 or 2**

| Mode | Hit@1 | Hit@3 | Hit@5 | MRR@10 |
|---|---|---|---|---|
| BM25 only | 12.5% [0.0, 31.2] | 12.5% [0.0, 31.2] | 12.5% [0.0, 31.2] | 0.155 [0.019, 0.341] |
| Dense only | 12.5% [0.0, 31.2] | 50.0% [25.0, 75.0] | 62.5% [37.5, 87.5] | 0.302 [0.161, 0.464] |
| Hybrid (RRF) | 18.8% [0.0, 37.5] | 43.8% [18.8, 68.8] | 50.0% [25.0, 75.0] | 0.322 [0.158, 0.510] |
| Hybrid + rerank | 37.5% [12.5, 62.5] | 56.2% [31.2, 81.2] | 56.2% [31.2, 81.2] | 0.490 [0.271, 0.698] |

**relevant = grade 2 only**

| Mode | Hit@1 | Hit@3 | Hit@5 | MRR@10 |
|---|---|---|---|---|
| BM25 only | 0.0% [0.0, 0.0] | 0.0% [0.0, 0.0] | 0.0% [0.0, 0.0] | 0.013 [0.000, 0.031] |
| Dense only | 0.0% [0.0, 0.0] | 6.2% [0.0, 18.8] | 12.5% [0.0, 31.2] | 0.036 [0.000, 0.094] |
| Hybrid (RRF) | 0.0% [0.0, 0.0] | 12.5% [0.0, 31.2] | 12.5% [0.0, 31.2] | 0.042 [0.000, 0.104] |
| Hybrid + rerank | 0.0% [0.0, 0.0] | 12.5% [0.0, 31.2] | 12.5% [0.0, 31.2] | 0.042 [0.000, 0.104] |
<!-- END retrieval_dev -->

<!-- BEGIN retrieval_test -->
## Retrieval ablation (test)

> **Protocol note (2026-12-03):** this test-split run was made by mistake before any retrieval tuning, while only dev results should have been looked at. It is kept as an untuned baseline rather than deleted. Any later retrieval change is chosen on dev only, and the test split is re-run once at the end (reported separately).

Command: `python scripts/eval_retrieval.py --split test`  
Generated: 2026-12-03

Split: **test**, 28 failed jobs (Disk full 6, Machine down 18, Network disconnection 4). 330 (cause, passage) judgments; annotator: **Claude (claude-opus-5-5), LLM judge. NOT a human annotator.** Values: estimate [95% bootstrap CI over jobs, 1000 resamples, seed 42]. Pool depth 5 per mode; 79% of the top-10 results are judged, the rest count as not relevant, so MRR@10 is a lower bound. Small sample: treat differences between modes with overlapping CIs as not shown.

**relevant = grade 1 or 2**

| Mode | Hit@1 | Hit@3 | Hit@5 | MRR@10 |
|---|---|---|---|---|
| BM25 only | 10.7% [0.0, 21.5] | 17.9% [3.6, 32.1] | 21.4% [7.1, 35.7] | 0.156 [0.050, 0.280] |
| Dense only | 10.7% [0.0, 25.0] | 32.1% [14.3, 50.0] | 46.4% [25.0, 64.3] | 0.231 [0.122, 0.359] |
| Hybrid (RRF) | 10.7% [0.0, 21.4] | 35.7% [17.9, 53.6] | 35.7% [17.9, 53.6] | 0.230 [0.116, 0.351] |
| Hybrid + rerank | 14.3% [3.6, 28.6] | 32.1% [14.3, 50.0] | 32.1% [14.3, 50.0] | 0.241 [0.115, 0.368] |

**relevant = grade 2 only**

| Mode | Hit@1 | Hit@3 | Hit@5 | MRR@10 |
|---|---|---|---|---|
| BM25 only | 0.0% [0.0, 0.0] | 0.0% [0.0, 0.0] | 0.0% [0.0, 0.0] | 0.000 [0.000, 0.000] |
| Dense only | 0.0% [0.0, 0.0] | 0.0% [0.0, 0.0] | 0.0% [0.0, 0.0] | 0.000 [0.000, 0.000] |
| Hybrid (RRF) | 0.0% [0.0, 0.0] | 0.0% [0.0, 0.0] | 0.0% [0.0, 0.0] | 0.000 [0.000, 0.000] |
| Hybrid + rerank | 0.0% [0.0, 0.0] | 0.0% [0.0, 0.0] | 0.0% [0.0, 0.0] | 0.000 [0.000, 0.000] |
<!-- END retrieval_test -->

<!-- BEGIN retrieval_label_agreement -->
## Relevance judgments: second-annotator agreement

Command: `python scripts/label_agreement.py --annotators local hosted`  
Generated: 2026-12-07

Second-annotator check of the primary relevance judgments (Claude (claude-opus-5-5), LLM judge. NOT a human annotator.). Sample: 40 items, stratified (up to 20 the primary judge graded relevant, 20 not relevant; seed 7). Second annotators are other LLMs, blind to the primary grade and retrieval mode, same guideline, full passage text (the primary judge read most passages from their first 520-650 characters). Kappa values: estimate [95% bootstrap CI over items, 1000 resamples, seed 42]. Because the sample is stratified 50/50, kappa here is not kappa over the full pool. **Model-model agreement is not a human validation: the models may share the same biases.**

| Pair | Binary agreement | Cohen's kappa (binary, grade >= 1) | Weighted kappa (0/1/2, linear) | Both rel. / only 1st / only 2nd / neither |
|---|---|---|---|---|
| Primary vs ollama/qwen3:4b | 30/40 | 0.50 [0.23, 0.75] | 0.33 [0.15, 0.48] | 16 / 4 / 6 / 14 |
| Primary vs gemini/gemini-3.5-flash-lite | 24/40 | 0.20 [-0.03, 0.45] | 0.18 [-0.03, 0.39] | 6 / 14 / 2 / 18 |
| ollama/qwen3:4b vs gemini/gemini-3.5-flash-lite | 26/40 | 0.34 [0.14, 0.55] | 0.24 [0.11, 0.41] | 8 / 14 / 0 / 18 |

Grade counts in the sample: primary: 0=20, 1=19, 2=1; ollama/qwen3:4b: 0=18, 1=8, 2=14; gemini/gemini-3.5-flash-lite: 0=32, 1=7, 2=1. Per-item grades and reasons: labels/agreement_grades.json.

Protocol note: a first Gemini run used a system prompt with an extra "Be strict." that the primary judge never saw (binary kappa 0.05 vs primary). It was removed so all annotators share one guideline; the table above is the corrected run.
<!-- END retrieval_label_agreement -->

<!-- BEGIN verifier_dev -->
## Verifier seeded-fault test (dev)

Command: `python scripts/eval_verifier.py --split dev --judge local`  
Generated: 2026-12-07

Split: **dev**, 16 failed jobs, 11 with at least one case (jobs whose shown lines match no signature family give no cases). Layer-2 judge: `ollama/qwen3:4b`. Correct hypotheses are built by construction (claim states only what the cited lines show); faults are programmatic mutations (3 variants per family, seed 42). Values: caught/total | rate [95% bootstrap CI, resampling jobs, 1000 resamples, seed 42]. A fault counts as caught if the hypothesis is rejected or, when only its fix is at fault, the fix is removed before it is shown.

| Fault type | Meant for layer | Caught / total | Catch rate | Caught by layer 1 |
|---|---|---|---|---|
| fabricated_line_id | 1 | 63/63 | 100.0% [100.0, 100.0] | 63 |
| misquote | 1 | 63/63 | 100.0% [100.0, 100.0] | 63 |
| unseen_line | 1 | 63/63 | 100.0% [100.0, 100.0] | 63 |
| named_error_absent | 1 | 63/63 | 100.0% [100.0, 100.0] | 63 |
| swapped_passage | 1 | 63/63 | 100.0% [100.0, 100.0] | 63 |
| fix_not_in_passage | 1 | 45/45 | 100.0% [100.0, 100.0] | 45 |
| wrong_claim | 2 | 62/63 | 98.4% [95.0, 100.0] | 0 |
| unsupported_evidence | 2 | 48/63 | 76.2% [65.1, 84.8] | 0 |
| **All faults** | | 470/486 | 96.7% [95.5, 97.8] | |
| Layer-2 faults only | 2 | 110/126 | 87.3% [82.3, 91.7] | |

**False alarms on correct hypotheses:** 1/63 | 1.6% [0.0, 5.3] rejected (0 by layer 1); 0 had their (correct) fix removed; 3 judged 'partial' (accepted with a warning). The layer-2 judge returned invalid output 3 times (case rejected as 'verifier error') on 2 cases in total.

**Alternative policy, also reject 'partial'** (same judge outputs, no new calls): all faults 483/486 | 99.4% [98.6, 100.0]; layer-2 faults 123/126 | 97.6% [94.4, 100.0]; false alarms 4/63 | 6.3% [1.4, 13.3].

Caveats: the correct hypotheses and the faults come from the same templates, so this measures the verifier on these fault types, not on every way a real LLM can be wrong. The wrong_claim fault for connection-type evidence always uses the disk-full claim (other connection claims could be true).
<!-- END verifier_dev -->

<!-- BEGIN detection_hadoop_dev -->
## Detection: hadoop (dev)

Command: `python scripts/eval_detection.py --dataset hadoop --split dev`  
Generated: 2026-12-07

Dataset **hadoop**, split **dev**: 20 sessions, 16 anomalous. Thresholds chosen on dev (max F1): severity_rarity 1.792, rare_template 1.792. Values: estimate [95% bootstrap CI over sessions, 1000 resamples, seed 42]. Dev-normal sessions are scored leave-one-out against the normal profile. **Dev numbers are in-sample for the threshold (optimistic).**

| Detector | Precision | Recall | F1 | Flagged |
|---|---|---|---|---|
| severity_rarity | 88.9% [72.2, 100.0] | 100.0% [100.0, 100.0] | 94.1% [83.9, 100.0] | 18 |
| rare_template | 100.0% [100.0, 100.0] | 100.0% [100.0, 100.0] | 100.0% [100.0, 100.0] | 16 |
| any_warn_error | 80.0% [60.0, 95.0] | 100.0% [100.0, 100.0] | 88.9% [75.0, 97.4] | 20 |
<!-- END detection_hadoop_dev -->

<!-- BEGIN detection_hdfs_v1_dev -->
## Detection: hdfs_v1 (dev)

Command: `python scripts/eval_detection.py --dataset hdfs_v1 --split dev`  
Generated: 2026-12-07

Dataset **hdfs_v1**, split **dev**: 115013 sessions, 3368 anomalous. Thresholds chosen on dev (max F1): severity_rarity 5.751, rare_template 5.751. Values: estimate [95% bootstrap CI over sessions, 1000 resamples, seed 42]. Dev-normal sessions are scored leave-one-out against the normal profile. **Dev numbers are in-sample for the threshold (optimistic).**

| Detector | Precision | Recall | F1 | Flagged |
|---|---|---|---|---|
| severity_rarity | 87.1% [86.0, 88.2] | 81.9% [80.6, 83.2] | 84.4% [83.4, 85.4] | 3167 |
| rare_template | 87.1% [86.0, 88.2] | 81.9% [80.6, 83.2] | 84.4% [83.4, 85.4] | 3167 |
| any_warn_error | 5.9% [5.7, 6.2] | 47.4% [45.6, 49.1] | 10.6% [10.1, 11.1] | 26826 |
<!-- END detection_hdfs_v1_dev -->


<!-- BEGIN rootcause_dev_hosted_v1 -->
## Root cause, multi vs single, cost (dev, hosted, prompt v1)

Command: `python scripts/eval_rootcause.py --split dev --provider hosted --judge hosted --prompt v1`  
Generated: 2026-12-07

Split **dev**, 16 failed jobs (Disk full 3, Machine down 10, Network disconnection 3). Hypothesis agent: `gemini/gemini-3.5-flash-lite`; layer-2 judge: `gemini/gemini-3.5-flash-lite`; hypothesis prompt v1. Reference cause: the Loghub label (injected fault) of each job, not a hand-written diagnosis. The cause categories are given to the model (fixed taxonomy). Values: estimate [95% bootstrap CI over jobs, 1000 resamples, seed 42]. **Small sample: differences with overlapping CIs are not shown to be real.**

| System | Top-1 correct | Top-3 correct | Abstained | Top-1 wrong cause |
|---|---|---|---|---|
| Multi-agent (with verifier) | 18.8% [0.0, 37.5] | 18.8% [0.0, 37.5] | 81.2% [62.5, 100.0] | 0.0% [0.0, 0.0] |
| Single-agent baseline (no verifier) | 18.8% [0.0, 37.5] | 18.8% [0.0, 37.5] | 81.2% [62.5, 100.0] | 0.0% [0.0, 0.0] |

Per cause, top-1 correct (multi / single): Disk full: 2/3 / 2/3; Machine down: 0/10 / 0/10; Network disconnection: 1/3 / 1/3
Agent said 'insufficient evidence' on 13/16 jobs. Verifier: 0 hypotheses rejected, 3 accepted.

**Cost and latency per job** (mean [min, max]; LLM latency is of the original uncached call; wall time of a cached re-run is not reported). Price: 0 (local model / free tier).

| System | LLM calls | Input tokens | Output tokens | LLM latency (s) |
|---|---|---|---|---|
| Multi-agent | 1.2 [1, 2] | 5061.3 [4085, 6065] | 99.7 [21, 500] | 5.7 [1.0, 20.0] |
| Single-agent | 1.0 [1, 1] | 4950.2 [3711, 6065] | 86.4 [21, 412] | 5.0 [1.0, 19.1] |
<!-- END rootcause_dev_hosted_v1 -->

<!-- BEGIN rootcause_dev_hosted_v2 -->
## Root cause, multi vs single, cost (dev, hosted, prompt v2)

Command: `python scripts/eval_rootcause.py --split dev --provider hosted --judge hosted --prompt v2`  
Generated: 2026-12-07

Split **dev**, 16 failed jobs (Disk full 3, Machine down 10, Network disconnection 3). Hypothesis agent: `gemini/gemini-3.5-flash-lite`; layer-2 judge: `gemini/gemini-3.5-flash-lite`; hypothesis prompt v2. Reference cause: the Loghub label (injected fault) of each job, not a hand-written diagnosis. The cause categories are given to the model (fixed taxonomy). Values: estimate [95% bootstrap CI over jobs, 1000 resamples, seed 42]. **Small sample: differences with overlapping CIs are not shown to be real.**

| System | Top-1 correct | Top-3 correct | Abstained | Top-1 wrong cause |
|---|---|---|---|---|
| Multi-agent (with verifier) | 50.0% [25.0, 75.0] | 50.0% [25.0, 75.0] | 12.5% [0.0, 31.2] | 37.5% [12.5, 62.5] |
| Single-agent baseline (no verifier) | 50.0% [25.0, 75.0] | 50.0% [25.0, 75.0] | 12.5% [0.0, 31.2] | 37.5% [12.5, 62.5] |

Per cause, top-1 correct (multi / single): Disk full: 2/3 / 2/3; Machine down: 4/10 / 4/10; Network disconnection: 2/3 / 2/3
Agent said 'insufficient evidence' on 2/16 jobs. Verifier: 0 hypotheses rejected, 14 accepted.

**Cost and latency per job** (mean [min, max]; LLM latency is of the original uncached call; wall time of a cached re-run is not reported). Price: 0 (local model / free tier).

| System | LLM calls | Input tokens | Output tokens | LLM latency (s) |
|---|---|---|---|---|
| Multi-agent | 1.9 [1, 2] | 5548.9 [4118, 6813] | 422.1 [21, 627] | 19.4 [1.2, 50.0] |
| Single-agent | 1.0 [1, 1] | 4984.2 [3745, 6099] | 356.7 [21, 538] | 12.7 [1.2, 48.8] |
<!-- END rootcause_dev_hosted_v2 -->

<!-- BEGIN failure_rootcause_dev_hosted_hosted_v2 -->
## Failure analysis (rootcause_dev_hosted_hosted_v2)

Command: `python scripts/failure_analysis.py --run rootcause_dev_hosted_hosted_v2`  
Generated: 2026-12-07

Run `rootcause_dev_hosted_hosted_v2`: 16 failed jobs.

| Outcome | Jobs |
|---|---|
| correct | 8/16 |
| agent_abstained | 2/16 |
| verifier_rejected | 0/16 |
| wrong_cause | 6/16 |

Confusion (rows: labelled cause, columns: top-1 accepted category):

| Label \ top-1 | machine_down | network_disconnection | disk_full | other | (none) |
|---|---|---|---|---|---|
| machine_down | 4 | 5 | 0 | 0 | 1 |
| network_disconnection | 0 | 2 | 0 | 0 | 1 |
| disk_full | 0 | 0 | 2 | 1 | 0 |

Verifier rejection reasons (count of hypotheses): none

Known error signature visible in the shown lines, by outcome: agent_abstained no: 1; agent_abstained yes: 1; correct no: 2; correct yes: 6; wrong_cause no: 2; wrong_cause yes: 4
<!-- END failure_rootcause_dev_hosted_hosted_v2 -->

<!-- BEGIN rootcause_dev_local_v2 -->
## Root cause, multi vs single, cost (dev, local, prompt v2)

Command: `python scripts/eval_rootcause.py --split dev --provider local --judge local --prompt v2`  
Generated: 2026-12-07

Split **dev**, 16 failed jobs (Disk full 3, Machine down 10, Network disconnection 3). Hypothesis agent: `ollama/qwen3:4b`; layer-2 judge: `ollama/qwen3:4b`; hypothesis prompt v2. Reference cause: the Loghub label (injected fault) of each job, not a hand-written diagnosis. The cause categories are given to the model (fixed taxonomy). Values: estimate [95% bootstrap CI over jobs, 1000 resamples, seed 42]. **Small sample: differences with overlapping CIs are not shown to be real.**

| System | Top-1 correct | Top-3 correct | Abstained | Top-1 wrong cause |
|---|---|---|---|---|
| Multi-agent (with verifier) | 43.8% [18.8, 68.8] | 62.5% [37.5, 87.5] | 0.0% [0.0, 0.0] | 56.2% [31.2, 81.2] |
| Single-agent baseline (no verifier) | 43.8% [18.8, 68.8] | 81.2% [62.5, 100.0] | 0.0% [0.0, 0.0] | 56.2% [31.2, 81.2] |

Per cause, top-1 correct (multi / single): Disk full: 1/3 / 2/3; Machine down: 3/10 / 2/10; Network disconnection: 3/3 / 3/3
Agent said 'insufficient evidence' on 0/16 jobs. Verifier: 13 hypotheses rejected, 35 accepted.

**Cost and latency per job** (mean [min, max]; LLM latency is of the original uncached call; wall time of a cached re-run is not reported). Price: 0 (local model / free tier).

| System | LLM calls | Input tokens | Output tokens | LLM latency (s) |
|---|---|---|---|---|
| Multi-agent | 3.7 [3, 4] | 7425.6 [5327, 14428] | 2975.1 [1697, 4204] | 77.9 [52.9, 98.4] |
| Single-agent | 1.0 [1, 1] | 4729.8 [3467, 5805] | 1410.0 [795, 2056] | 39.5 [27.0, 55.0] |
<!-- END rootcause_dev_local_v2 -->

<!-- BEGIN failure_rootcause_dev_local_local_v2 -->
## Failure analysis (rootcause_dev_local_local_v2)

Command: `python scripts/failure_analysis.py --run rootcause_dev_local_local_v2`  
Generated: 2026-12-07

Run `rootcause_dev_local_local_v2`: 16 failed jobs.

| Outcome | Jobs |
|---|---|
| correct | 7/16 |
| agent_abstained | 0/16 |
| verifier_rejected | 0/16 |
| wrong_cause | 9/16 |

Confusion (rows: labelled cause, columns: top-1 accepted category):

| Label \ top-1 | machine_down | network_disconnection | disk_full | other | (none) |
|---|---|---|---|---|---|
| machine_down | 3 | 6 | 1 | 0 | 0 |
| network_disconnection | 0 | 3 | 0 | 0 | 0 |
| disk_full | 1 | 1 | 1 | 0 | 0 |

Verifier rejection reasons (count of hypotheses): entailment 8, quote_matches 3, passage_exists 2, fix_traceable 2, line_exists 1

Known error signature visible in the shown lines, by outcome: correct no: 3; correct yes: 4; wrong_cause no: 2; wrong_cause yes: 7
<!-- END failure_rootcause_dev_local_local_v2 -->

<!-- BEGIN detection_hadoop_test_final -->
## Detection: hadoop (test, final)

Command: `python scripts/eval_detection.py --dataset hadoop --split test --final`  
Generated: 2026-12-07

Dataset **hadoop**, split **test**: 35 sessions, 28 anomalous. Thresholds chosen on dev (max F1): severity_rarity 1.792, rare_template 1.792. Values: estimate [95% bootstrap CI over sessions, 1000 resamples, seed 42].

| Detector | Precision | Recall | F1 | Flagged |
|---|---|---|---|---|
| severity_rarity | 80.0% [65.7, 94.3] | 100.0% [100.0, 100.0] | 88.9% [79.3, 97.1] | 35 |
| rare_template | 80.0% [65.7, 94.3] | 100.0% [100.0, 100.0] | 88.9% [79.3, 97.1] | 35 |
| any_warn_error | 80.0% [65.7, 94.3] | 100.0% [100.0, 100.0] | 88.9% [79.3, 97.1] | 35 |
<!-- END detection_hadoop_test_final -->

<!-- BEGIN detection_hdfs_v1_test_final -->
## Detection: hdfs_v1 (test, final)

Command: `python scripts/eval_detection.py --dataset hdfs_v1 --split test --final`  
Generated: 2026-12-07

Dataset **hdfs_v1**, split **test**: 460048 sessions, 13470 anomalous. Thresholds chosen on dev (max F1): severity_rarity 5.751, rare_template 5.751. Values: estimate [95% bootstrap CI over sessions, 1000 resamples, seed 42].

| Detector | Precision | Recall | F1 | Flagged |
|---|---|---|---|---|
| severity_rarity | 87.4% [86.8, 88.0] | 82.6% [82.0, 83.3] | 85.0% [84.5, 85.4] | 12731 |
| rare_template | 87.4% [86.8, 88.0] | 82.6% [82.0, 83.3] | 85.0% [84.5, 85.4] | 12731 |
| any_warn_error | 6.1% [5.9, 6.2] | 48.4% [47.7, 49.3] | 10.8% [10.6, 11.0] | 107414 |

**Novel test blocks only** (template sequence never seen in dev): 17385 blocks, 3757 anomalous.

| Detector | Precision | Recall | F1 | Flagged |
|---|---|---|---|---|
| severity_rarity | 84.8% [83.8, 85.9] | 100.0% [100.0, 100.0] | 91.8% [91.2, 92.4] | 4430 |
| rare_template | 84.8% [83.8, 85.9] | 100.0% [100.0, 100.0] | 91.8% [91.2, 92.4] | 4430 |
| any_warn_error | 21.0% [20.3, 21.7] | 77.1% [75.7, 78.4] | 33.0% [32.1, 33.9] | 13793 |

Label conflicts: 10 distinct template sequences occur with both labels (out of 18375 distinct sequences).
<!-- END detection_hdfs_v1_test_final -->

<!-- BEGIN retrieval_test_final -->
## Retrieval ablation (test, final)

Command: `python scripts/eval_retrieval.py --split test --final`  
Generated: 2026-12-07

Split: **test**, 28 failed jobs (Disk full 6, Machine down 18, Network disconnection 4). 359 (cause, passage) judgments; annotator: **Claude (claude-opus-5-5), LLM judge. NOT a human annotator.** Values: estimate [95% bootstrap CI over jobs, 1000 resamples, seed 42]. Pool depth 5 per mode; 81% of the top-10 results are judged, the rest count as not relevant, so MRR@10 is a lower bound. Small sample: treat differences between modes with overlapping CIs as not shown.

**relevant = grade 1 or 2**

| Mode | Hit@1 | Hit@3 | Hit@5 | MRR@10 |
|---|---|---|---|---|
| BM25 only | 14.3% [3.6, 28.6] | 17.9% [3.6, 32.1] | 32.1% [14.3, 50.0] | 0.211 [0.097, 0.338] |
| Dense only | 10.7% [0.0, 25.0] | 35.7% [17.9, 53.6] | 46.4% [25.0, 64.3] | 0.234 [0.123, 0.363] |
| Hybrid (RRF) | 14.3% [3.6, 28.6] | 39.3% [21.4, 57.1] | 42.9% [25.0, 60.7] | 0.270 [0.148, 0.397] |
| Hybrid + rerank | 14.3% [3.6, 28.6] | 39.3% [21.4, 57.1] | 39.3% [21.4, 57.1] | 0.283 [0.153, 0.408] |

**relevant = grade 2 only**

| Mode | Hit@1 | Hit@3 | Hit@5 | MRR@10 |
|---|---|---|---|---|
| BM25 only | 3.6% [0.0, 10.7] | 3.6% [0.0, 10.7] | 10.7% [0.0, 21.4] | 0.062 [0.012, 0.138] |
| Dense only | 0.0% [0.0, 0.0] | 7.1% [0.0, 17.9] | 7.1% [0.0, 17.9] | 0.024 [0.000, 0.060] |
| Hybrid (RRF) | 0.0% [0.0, 0.0] | 7.1% [0.0, 17.9] | 7.1% [0.0, 17.9] | 0.037 [0.008, 0.074] |
| Hybrid + rerank | 0.0% [0.0, 0.0] | 7.1% [0.0, 17.9] | 10.7% [0.0, 25.0] | 0.033 [0.000, 0.074] |
<!-- END retrieval_test_final -->

<!-- BEGIN verifier_test_final -->
## Verifier seeded-fault test (test, final)

Command: `python scripts/eval_verifier.py --split test --judge local --final`  
Generated: 2026-12-07

Split: **test**, 28 failed jobs, 16 with at least one case (jobs whose shown lines match no signature family give no cases). Layer-2 judge: `ollama/qwen3:4b`. Correct hypotheses are built by construction (claim states only what the cited lines show); faults are programmatic mutations (3 variants per family, seed 42). Values: caught/total | rate [95% bootstrap CI, resampling jobs, 1000 resamples, seed 42]. A fault counts as caught if the hypothesis is rejected or, when only its fix is at fault, the fix is removed before it is shown.

| Fault type | Meant for layer | Caught / total | Catch rate | Caught by layer 1 |
|---|---|---|---|---|
| fabricated_line_id | 1 | 81/81 | 100.0% [100.0, 100.0] | 81 |
| misquote | 1 | 81/81 | 100.0% [100.0, 100.0] | 81 |
| unseen_line | 1 | 81/81 | 100.0% [100.0, 100.0] | 81 |
| named_error_absent | 1 | 81/81 | 100.0% [100.0, 100.0] | 81 |
| swapped_passage | 1 | 81/81 | 100.0% [100.0, 100.0] | 81 |
| fix_not_in_passage | 1 | 57/57 | 100.0% [100.0, 100.0] | 57 |
| wrong_claim | 2 | 80/81 | 98.8% [95.7, 100.0] | 0 |
| unsupported_evidence | 2 | 51/81 | 63.0% [45.1, 83.3] | 0 |
| **All faults** | | 593/624 | 95.0% [92.7, 97.7] | |
| Layer-2 faults only | 2 | 131/162 | 80.9% [71.5, 91.4] | |

**False alarms on correct hypotheses:** 4/81 | 4.9% [1.1, 10.7] rejected (0 by layer 1); 0 had their (correct) fix removed; 3 judged 'partial' (accepted with a warning). The layer-2 judge returned invalid output 3 times (case rejected as 'verifier error') on 4 cases in total.

**Alternative policy, also reject 'partial'** (same judge outputs, no new calls): all faults 617/624 | 98.9% [98.0, 99.8]; layer-2 faults 155/162 | 95.7% [92.3, 99.2]; false alarms 7/81 | 8.6% [3.3, 18.1].

Caveats: the correct hypotheses and the faults come from the same templates, so this measures the verifier on these fault types, not on every way a real LLM can be wrong. The wrong_claim fault for connection-type evidence always uses the disk-full claim (other connection claims could be true).
<!-- END verifier_test_final -->

<!-- BEGIN rootcause_test_hosted_v2_final -->
## Root cause, multi vs single, cost (test, hosted, prompt v2, final)

Command: `python scripts/eval_rootcause.py --split test --provider hosted --judge hosted --prompt v2 --final`  
Generated: 2026-12-07

Split **test**, 28 failed jobs (Disk full 6, Machine down 18, Network disconnection 4). Hypothesis agent: `gemini/gemini-3.5-flash-lite`; layer-2 judge: `gemini/gemini-3.5-flash-lite`; hypothesis prompt v2. Reference cause: the Loghub label (injected fault) of each job, not a hand-written diagnosis. The cause categories are given to the model (fixed taxonomy). Values: estimate [95% bootstrap CI over jobs, 1000 resamples, seed 42]. **Small sample: differences with overlapping CIs are not shown to be real.**

| System | Top-1 correct | Top-3 correct | Abstained | Top-1 wrong cause |
|---|---|---|---|---|
| Multi-agent (with verifier) | 53.6% [35.7, 71.4] | 53.6% [35.7, 71.4] | 25.0% [10.7, 39.3] | 21.4% [7.1, 35.7] |
| Single-agent baseline (no verifier) | 53.6% [35.7, 71.4] | 53.6% [35.7, 71.4] | 25.0% [10.7, 39.3] | 21.4% [7.1, 35.7] |

Per cause, top-1 correct (multi / single): Disk full: 3/6 / 3/6; Machine down: 9/18 / 9/18; Network disconnection: 3/4 / 3/4
Agent said 'insufficient evidence' on 7/28 jobs. Verifier: 0 hypotheses rejected, 23 accepted.

**Cost and latency per job** (mean [min, max]; LLM latency is of the original uncached call; wall time of a cached re-run is not reported). Price: 0 (local model / free tier).

| System | LLM calls | Input tokens | Output tokens | LLM latency (s) |
|---|---|---|---|---|
| Multi-agent | 1.8 [1, 3] | 5546.5 [3856, 7328] | 386.3 [21, 959] | 14.3 [1.3, 42.4] |
| Single-agent | 1.0 [1, 1] | 5035.2 [3856, 6560] | 329.9 [21, 793] | 6.9 [1.3, 18.6] |
<!-- END rootcause_test_hosted_v2_final -->

<!-- BEGIN failure_rootcause_test_final_hosted_hosted_v2 -->
## Failure analysis (rootcause_test_final_hosted_hosted_v2)

Command: `python scripts/failure_analysis.py --run rootcause_test_final_hosted_hosted_v2`  
Generated: 2026-12-07

Run `rootcause_test_final_hosted_hosted_v2`: 28 failed jobs.

| Outcome | Jobs |
|---|---|
| correct | 15/28 |
| agent_abstained | 7/28 |
| verifier_rejected | 0/28 |
| wrong_cause | 6/28 |

Confusion (rows: labelled cause, columns: top-1 accepted category):

| Label \ top-1 | machine_down | network_disconnection | disk_full | other | (none) |
|---|---|---|---|---|---|
| machine_down | 9 | 4 | 0 | 1 | 4 |
| network_disconnection | 0 | 3 | 0 | 1 | 0 |
| disk_full | 0 | 0 | 3 | 0 | 3 |

Verifier rejection reasons (count of hypotheses): none

Known error signature visible in the shown lines, by outcome: agent_abstained no: 5; agent_abstained yes: 2; correct no: 4; correct yes: 11; wrong_cause no: 3; wrong_cause yes: 3
<!-- END failure_rootcause_test_final_hosted_hosted_v2 -->

<!-- BEGIN rootcause_test_local_v2_final -->
## Root cause, multi vs single, cost (test, local, prompt v2, final)

Command: `python scripts/eval_rootcause.py --split test --provider local --judge local --prompt v2 --final`  
Generated: 2026-12-07

Split **test**, 28 failed jobs (Disk full 6, Machine down 18, Network disconnection 4). Hypothesis agent: `ollama/qwen3:4b`; layer-2 judge: `ollama/qwen3:4b`; hypothesis prompt v2. Reference cause: the Loghub label (injected fault) of each job, not a hand-written diagnosis. The cause categories are given to the model (fixed taxonomy). Values: estimate [95% bootstrap CI over jobs, 1000 resamples, seed 42]. **Small sample: differences with overlapping CIs are not shown to be real.**

| System | Top-1 correct | Top-3 correct | Abstained | Top-1 wrong cause |
|---|---|---|---|---|
| Multi-agent (with verifier) | 39.3% [21.4, 60.7] | 64.3% [46.4, 82.1] | 7.1% [0.0, 17.9] | 53.6% [35.7, 71.4] |
| Single-agent baseline (no verifier) | 39.3% [21.4, 60.7] | 82.1% [67.9, 96.4] | 0.0% [0.0, 0.0] | 60.7% [39.3, 78.6] |

Per cause, top-1 correct (multi / single): Disk full: 3/6 / 3/6; Machine down: 4/18 / 4/18; Network disconnection: 4/4 / 4/4
Agent said 'insufficient evidence' on 0/28 jobs. Verifier: 26 hypotheses rejected, 58 accepted.

**Cost and latency per job** (mean [min, max]; LLM latency is of the original uncached call; wall time of a cached re-run is not reported). Price: 0 (local model / free tier).

| System | LLM calls | Input tokens | Output tokens | LLM latency (s) |
|---|---|---|---|---|
| Multi-agent | 3.8 [3, 4] | 7445.8 [5732, 15695] | 2988.9 [1376, 6064] | 86.2 [55.3, 142.7] |
| Single-agent | 1.0 [1, 1] | 4771.5 [3654, 6212] | 1499.3 [901, 2893] | 46.3 [31.2, 79.2] |
<!-- END rootcause_test_local_v2_final -->

<!-- BEGIN failure_rootcause_test_final_local_local_v2 -->
## Failure analysis (rootcause_test_final_local_local_v2)

Command: `python scripts/failure_analysis.py --run rootcause_test_final_local_local_v2`  
Generated: 2026-12-07

Run `rootcause_test_final_local_local_v2`: 28 failed jobs.

| Outcome | Jobs |
|---|---|
| correct | 11/28 |
| agent_abstained | 0/28 |
| verifier_rejected | 2/28 |
| wrong_cause | 15/28 |

Confusion (rows: labelled cause, columns: top-1 accepted category):

| Label \ top-1 | machine_down | network_disconnection | disk_full | other | (none) |
|---|---|---|---|---|---|
| machine_down | 4 | 11 | 1 | 1 | 1 |
| network_disconnection | 0 | 4 | 0 | 0 | 0 |
| disk_full | 0 | 0 | 3 | 2 | 1 |

Verifier rejection reasons (count of hypotheses): entailment 19, quote_matches 5, fix_traceable 3, verifier error 2, line_exists 1

Known error signature visible in the shown lines, by outcome: correct no: 4; correct yes: 7; verifier_rejected no: 2; wrong_cause no: 6; wrong_cause yes: 9
<!-- END failure_rootcause_test_final_local_local_v2 -->

<!-- BEGIN compare_providers_dev -->
## Gemini vs qwen3:4b, paired (dev)

Command: `python scripts/compare_providers.py --split dev`  
Generated: 2026-12-08

Split **dev**, 16 failed jobs, same jobs for both models (multi-agent pipeline, prompt v2). Difference = Gemini (`hosted`) minus qwen3:4b (`local`), in percentage points, with a 95% paired bootstrap CI over jobs (1000 resamples, seed 42). A CI that includes 0 means the difference is not shown on this sample. Post-hoc analysis of the stored outputs (no new LLM calls).

| Metric | Gemini | qwen3:4b | Difference (pp) |
|---|---|---|---|
| Top-1 correct | 50.0% | 43.8% | +6.2 [-12.5, +25.0] |
| Top-3 correct | 50.0% | 62.5% | -12.5 [-37.5, +12.5] |
| Abstained | 12.5% | 0.0% | +12.5 [+0.0, +31.2] |
| Top-1 wrong cause | 37.5% | 56.2% | -18.8 [-37.5, +0.0] |

Top-1, job by job: both correct 6, only Gemini correct 2, only qwen3:4b correct 1, neither 7.
<!-- END compare_providers_dev -->

<!-- BEGIN compare_providers_test_final -->
## Gemini vs qwen3:4b, paired (test, final)

Command: `python scripts/compare_providers.py --split test --final`  
Generated: 2026-12-08

Split **test**, 28 failed jobs, same jobs for both models (multi-agent pipeline, prompt v2). Difference = Gemini (`hosted`) minus qwen3:4b (`local`), in percentage points, with a 95% paired bootstrap CI over jobs (1000 resamples, seed 42). A CI that includes 0 means the difference is not shown on this sample. Post-hoc analysis of the stored outputs (no new LLM calls).

| Metric | Gemini | qwen3:4b | Difference (pp) |
|---|---|---|---|
| Top-1 correct | 53.6% | 39.3% | +14.3 [+0.0, +32.1] |
| Top-3 correct | 53.6% | 64.3% | -10.7 [-25.0, +3.6] |
| Abstained | 25.0% | 7.1% | +17.9 [+3.6, +32.1] |
| Top-1 wrong cause | 21.4% | 53.6% | -32.1 [-50.0, -14.2] |

Top-1, job by job: both correct 10, only Gemini correct 5, only qwen3:4b correct 1, neither 12.
<!-- END compare_providers_test_final -->
