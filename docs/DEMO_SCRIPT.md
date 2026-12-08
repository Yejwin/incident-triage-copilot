# 2-minute demo script

For a screen recording of the deployed demo. Open the app a few minutes before recording (it sleeps after 12 h
idle). Browser at 100% zoom, 1280x800 or larger. Times are targets; spoken lines are a guide, not a script to read.

| Time | On screen | Say |
|---|---|---|
| 0:00-0:15 | Title, Triage tab. | "When a Hadoop job fails, an engineer has to read thousands of log lines. This tool proposes ranked root causes, and every claim has to cite the exact log lines behind it." |
| 0:15-0:25 | Open the sample dropdown; pick **Network disconnection**. Point at the model (Gemini) and Mode (replay). | "These are held-out test jobs. This is a replay of the scored test run, and the app says so: nothing is called live." |
| 0:25-0:45 | Click **Run triage**. Let the five steps finish. Expand step 1, scroll a little. | "Step one is deterministic: it groups this job's 3,600 log lines into templates and keeps the unusual ones. Green lines are the ones an accepted hypothesis cites, with the quoted span highlighted." |
| 0:45-0:55 | Expand step 2 briefly. | "Step two retrieves Apache Hadoop documentation, hybrid keyword plus embedding search with a reranker." |
| 0:55-1:10 | Scroll to the Report: the accepted hypothesis, its cited lines, the reference label line. | "Step three, an LLM proposes causes in a strict JSON format, and step four verifies them: first deterministic checks that every cited line exists and every quote is verbatim, then an LLM check that the evidence supports the claim." |
| 1:10-1:35 | Switch Model to **qwen3:4b**, pick the **FAILURE CASE** sample, Run. Scroll to the rejected hypotheses and open "Verifier details" on one. | "Here's a failure. The local model reads a crashed machine as a network fault, probably because the surviving nodes keep retrying connections to it. The verifier rejected a hypothesis with a mistyped line id, but it accepted the network story because the evidence does support it. It checks support, not truth." |
| 1:35-1:55 | Evaluation tab; the root-cause table, then the verifier table. | "Every number here comes from a script, with 95% confidence intervals. On 28 test jobs the top cause matches the label about half the time with Gemini. The verifier caught 95% of 624 seeded faults, but it did not improve top-1 over a single-agent baseline, and I report that." |
| 1:55-2:00 | About tab. | "Limitations are listed in the app and in the repo." |

## README GIF (about 15 s)

Record 0:15-0:55 above (pick sample, Run, steps finishing, scroll to a green highlighted line), at 960 px wide
and 10 fps, and save it as `docs/demo.gif` (keep it under ~5 MB). The README already points to that path.
