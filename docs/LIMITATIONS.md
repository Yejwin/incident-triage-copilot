# Limitations

What the results do and do not show. Numbers are from [results.md](results.md).

## Evaluation data

- **Small samples.** 28 failed test jobs (16 dev). Most 95% CIs are 30 to 40 points wide; differences between
  systems are mostly not shown. HDFS (460,048 test blocks) is large but is used for detection only.
- **The reference cause is a dataset label, not a diagnosis.** Each Loghub Hadoop job carries the fault that was
  injected (machine down, network disconnection, disk full). There is no hand-labelled golden set of root causes;
  "top-1 correct" means "top-1 category matches the injected-fault label".
- **Fixed taxonomy.** The model is told the three categories (plus "other"). It picks among known causes; it does
  not discover new ones. Results would be lower on open-ended diagnosis.
- **Related splits.** No job is in both splits and no test job duplicates a dev job, but dev and test jobs come
  from the same 7 cluster runs (the same machines), and 19 of 35 test jobs have a dev job with template-set
  Jaccard >= 0.9. Test results may be optimistic for a new cluster. On HDFS most test blocks repeat a dev template
  sequence, so detection is also reported on the 17,385 "novel" test blocks.
- **Skewed classes.** 18 of 28 failed test jobs are machine down; network has 4 jobs and disk full 6, so per-cause
  numbers are anecdotal.
- **Hadoop detection is uninformative.** Every detector flagged all 35 test jobs; the dev threshold came from 4
  normal jobs.

## Labels and protocol

- **Retrieval relevance was graded by an LLM** (Claude), not a person. A second-annotator check with two other
  LLMs on 40 items gave binary kappa 0.50 [0.23, 0.75] (qwen3:4b) and 0.20 [-0.03, 0.45] (Gemini). Model-model
  agreement is not human validation.
- **Corpus change informed by results.** The Hadoop default-config files were added to the corpus after the first
  dev retrieval run found no passage explaining the failures.
- **One test-split retrieval run was made by mistake early on** (before tuning); it is kept in results.md, labelled,
  as an untuned baseline. Everything else on test ran once, at the end.
- **Choices made on dev:** prompt v2 (v1 abstained on 13 of 16 dev jobs with Gemini), the fix-removal policy,
  accepting "partial" verdicts with a warning, thresholds.
- **Post-hoc analysis.** The paired Gemini vs qwen3:4b comparison was added after the final run; it re-reads stored
  outputs, nothing was re-run or re-tuned.

## The system

- **The verifier checks support, not truth.** A wrong cause with supporting lines passes (the machine-down vs
  network confusion), and a correct but over-specified claim can be rejected. See
  [FAILURE_ANALYSIS.md](FAILURE_ANALYSIS.md).
- **The verifier did not improve the top-1 match** on dev or test; with qwen3:4b it lowered top-3 by removing
  correct lower-ranked hypotheses. It costs about twice the LLM time.
- **Layer-2 judge is a 4B local model.** It missed 30 of 81 "evidence does not support the claim" faults on test
  and returned invalid output 3 times in a row on 4 of 705 seeded cases.
- **Seeded faults are synthetic.** Correct hypotheses and faults come from the same templates; real LLM errors are
  more varied (example 3 in the failure analysis is a kind the seeded test does not cover).
- **Limited view of the logs.** The agent sees at most 10 clusters x 3 lines (and 5 passages), chosen by rarity;
  the decisive line can be left out.
- **Docs vs logs version gap.** The corpus describes Hadoop 3.x (2026 trunk); the logs are from a 2015 Hadoop 2.x
  cluster. Suggested fixes may not apply as written; only 7.1% of test jobs had a passage graded "directly explains
  it" in the top 3.
- **Hardware.** qwen3:4b runs on a 6 GB laptop GPU with a 10,240-token context and thinking mode off; larger
  contexts spilled to CPU and timed out. A bigger local model was not tried.
- **Gemini free tier** sends prompts that may be used to improve Google's products; only public Loghub lines and
  Apache-2.0 docs are sent. The model name and free limits can change.

## The demo

- The public demo replays 4 hand-picked test jobs (one per cause plus one failure case). They are not
  representative; the Evaluation tab has the full results.
- No "paste your own logs" box: the parser is built for the Loghub Hadoop format.
- Live runs are local only (`TRIAGE_ALLOW_LIVE=1`), so the public demo never spends API quota.
