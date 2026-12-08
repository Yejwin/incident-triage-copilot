# Failure analysis

Real examples where the system is wrong, and why. All come from the final test-set runs (prompt v2): the stored
outputs are `data/processed/rootcause_test_final_{local_local,hosted_hosted}_v2.json` (regenerated from the LLM
cache by `scripts/run_eval.py --split test --final --prompt v2`), and the counts are from the "Failure analysis"
sections of [results.md](results.md). The first example is also in the demo, as a replay.

"Signature visible" means one of the known error patterns (no route to host, disk space, connection retries,
connection reset, timeout, lease, unknown host, contact with the resource manager) occurs in the log lines the
agent was shown.

## Outcome counts (test, 28 failed jobs)

| Outcome | Gemini | qwen3:4b |
|---|---|---|
| Top-1 matches the label | 15 | 11 |
| Agent abstained | 7 | 0 |
| Verifier rejected every hypothesis | 0 | 2 |
| Top-1 is a wrong cause | 6 | 15 |

Machine-down jobs read as a network fault: 11 of 18 with qwen3:4b, 4 of 18 with Gemini. This is the largest
error by far.

## 1. Machine down read as a network fault, and the verifier agrees

Job `application_1445062781478_0012` (label: Machine down), qwen3:4b. The shown clusters include
`Retrying connect to server: 04DN8IQ.fareast.corp.microsoft.com/10.86.164.9:64484. Already tried ...` and
`Container released on a *lost* node`.

- Accepted, rank 1, **network_disconnection**: "The node 04DN8IQ... is unreachable due to network issues, causing
  repeated connection retries", citing the retry lines. Layer 1 passes and the judge says supported: the lines
  really do show retries to that host.
- Rejected, **machine_down** (the right cause): "The node 04DN8IQ... has crashed or been powered off, causing
  containers to be released on a lost node", citing the `Container released on a *lost* node` lines. The judge
  said unsupported because those lines do not name that host. The claim over-reached by naming a node the cited
  lines do not mention; the cause itself was right.
- Rejected, other: one cited `line_id` had a mistyped digit (`14450628781478`); layer 1 caught it.

**Why:** when a machine goes down, the surviving nodes keep retrying connections to it, so the logs look like a
network fault. Both causes produce connection errors; what separates them (the node is gone, not just
unreachable) is weakly visible in the lines. The verifier checks whether the evidence supports the claim, not
whether the claim is the true cause, so it accepted a well-supported wrong cause and rejected a correct but
over-specific one. Gemini got this job right with a more careful claim ("Task attempts were killed because they
were running on a node that became lost and unusable"), but made the same network reading on 4 other machine-down
jobs, e.g. `application_1445062781478_0013`: "connections were forcibly closed by remote hosts or servers became
unreachable".

## 2. No disk error in the shown lines: Gemini abstains, qwen3:4b guesses

Job `application_1445182159119_0005` (label: Disk full). None of the known signatures is in the shown lines; the
top clusters are scheduler progress lines (`PendingReds:1 ScheduledMaps:2 ...`) and job-history file paths.

- Gemini answered "insufficient evidence". With no visible disk error, that is the right call.
- qwen3:4b proposed three causes: a reducer slow-start misconfiguration, a network disconnection, and a full disk
  "because intermediate files are being written to a disk". The judge said the last two were unsupported (the
  cited lines are file paths and progress counters), and the first could not be checked because the judge's
  output was invalid JSON 3 times (a "verifier error", which rejects the hypothesis). The system abstained, which
  is the right outcome, but by elimination.

**Why:** the parser ranks clusters by rarity against normal jobs, and for this job the rare clusters are not the
error. The disk error may be in lines not shown (the agent sees at most 10 clusters x 3 lines). Of Gemini's 7
abstentions, 5 had no signature in the shown lines.

## 3. A real but irrelevant observation passes the verifier

Job `application_1445182159119_0001` (label: Disk full), qwen3:4b. Accepted, category other: "The job completed
successfully but the history files were not properly cleaned up, leaving temporary files in the
done_intermediate directory", citing `/history/done_intermediate/...` path lines. The agent repeated the same
claim three times; one copy was rejected because a quote had a changed digit (`1445235987678` vs
`1445235687678`), the other two were accepted with the fix removed (no valid passage).

**Why:** the cited lines do show those paths, so the evidence "supports" the observation; nothing checks that the
observation explains the failure. It also shows that the agent does not de-duplicate its hypotheses.

## 4. Visible evidence, but Gemini abstains

Job `application_1445062781478_0020` (label: Machine down). Connection-retry signatures are in the shown lines,
yet Gemini answered "insufficient evidence"; qwen3:4b called it a network fault. 2 of Gemini's 7 abstentions had a
signature visible. Prompt v2 tells the model to abstain only if no cluster shows an error or warning, so this is
the model not following the instruction.

## What would help (not done)

- Give the agent a cue that separates "node lost" from "network" (e.g. `lost node` and `unusable node` lines,
  or which hosts stop logging), and test it on dev only.
- Let the verifier ask a second question: does the claim explain the job's failure, not only "is it supported".
- Show more than 3 lines per cluster for the top clusters, or pick lines by error level.
- De-duplicate hypotheses before verification.
