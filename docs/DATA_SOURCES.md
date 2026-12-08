# Data sources

Every source used by this project, with its licence as read from the official page. Checked 2026-12-03.

## Log datasets

### Loghub: Hadoop (MapReduce) (PRIMARY, proposed)

| Field | Value |
|---|---|
| URL | https://github.com/logpai/loghub (dataset folder `Hadoop/`); files: https://zenodo.org/records/8196385 (DOI 10.5281/zenodo.8196385, v8) |
| Licence | Custom "LICENSE OF LOGHUB": free "for research or academic work", on condition that any usage or distribution refers to the loghub repo URL and cites the Loghub paper (Zhu et al., ISSRE 2023). The licence notice must be included in all copies. **Conflict:** the Zenodo record lists the licence as CC-BY-4.0. We follow the stricter repo licence. |
| Our use | Academic/portfolio project (fits "research or academic work"). The raw data is NOT committed to git; a download script fetches it. Log lines shown in the demo include the licence notice and citation. **Redistributed excerpt (2026-12-08):** the demo replays in `demo_cache/replays/` (committed) hold about 30 log lines per job for 4 test jobs; each replay carries the notice, the UI shows it, and the full licence text is in `demo_cache/LOGHUB_LICENSE.txt` (fetched from the repo's LICENSE). |
| Size | Hadoop.zip 3.4 MB (md5 `34e28a9943704fd54933e2b455829fcc`, verified locally); 52 MB unzipped, 55 jobs, 978 container log files, 394,308 lines. |
| Labels | `abnormal_label.txt`: per job (application ID), one of Normal / Machine down / Network disconnection / Disk full, for two apps (WordCount, PageRank). Counts: Normal 11, Machine down 28, Network disconnection 7, Disk full 9. |
| Download | `curl -L -o Hadoop.zip "https://zenodo.org/records/8196385/files/Hadoop.zip?download=1"` |

### Loghub: other candidates (same licence)

| Dataset | Labels | Size (Zenodo archive) | Note |
|---|---|---|---|
| HDFS_v1 (**SECONDARY, approved 2026-12-03, detection only**) | normal/anomaly per block (`preprocessed/anomaly_label.csv`) | 186.6 MB (md5 `76a24b4d9a6164d543fb275f89773260`, verified locally); 1.9 GB unzipped | Verified locally: 11,175,629 lines; 575,061 blocks, 16,838 Anomaly / 558,223 Normal. No cause labels. Not committed to git. |
| HDFS_v3 TraceBench | per trace, 17 injected fault types | 567.4 MB | Possible secondary with cause labels; not downloaded. |
| BGL | per line: `-` = non-alert, otherwise alert category tag | 57.5 MB | No sessions (needs time windows). |
| OpenStack | labelled (injected anomalies) | 5.4 MB | Not inspected yet. |
| Thunderbird | per line alerts | 2.0 GB | Over the 1 GB limit; not downloaded. |

## Knowledge corpus

### Apache Hadoop documentation and release notes (PRIMARY, proposed)

| Field | Value |
|---|---|
| URL | https://github.com/apache/hadoop (branch `trunk`, `**/src/site/**/*.md`) |
| Licence | Apache License 2.0 (repo `LICENSE.txt`, read 2026-12-03). |
| Our use | Chunk into passages for retrieval. Keep the Apache 2.0 notice and the source path on every passage. |
| Size | 201 user-doc markdown files (4.55 MB, about 3,000 passages at ~1,500 chars, an estimate, not yet chunked); 336 changelog/release-note files (8.85 MB of JIRA issue summaries). |

Added 2026-12-07 (same commit, same licence): the default configuration files `core-default.xml`,
`hdfs-default.xml`, `yarn-default.xml`, `mapred-default.xml` (under `src/main/resources/`), one passage per
documented property. Added **after** the first dev retrieval run showed no passage that explains the failure modes,
so this is a corpus change informed by results; stated in the README limitations.

Status (2026-12-03): **in use.** Pinned to commit `84f6d3953eb0c2d5ea5a099a94716822b65b3940`
(trunk, 2026-12-03T08:07:49Z); fetched by `scripts/fetch_corpus.py` (537 files, 13,404,738 bytes); passage counts
in docs/results.md ("Knowledge corpus"). Note: the docs describe current Hadoop 3.x; the logs are from a 2015
Hadoop 2.x cluster, so some settings may differ by version. Raw files and passages are not committed to git.

## Models

| Model | Use | Licence (Hugging Face card, checked 2026-12-03) | Pinned revision |
|---|---|---|---|
| BAAI/bge-small-en-v1.5 | dense embeddings | MIT | `5c38ec7c405ec4b44b94cc5a9bb96e735b38267a` |
| cross-encoder/ms-marco-MiniLM-L6-v2 | reranking | Apache-2.0 | `233902d25c440f23af6f7d6e94d2946bac0bee0a` |
| qwen3:4b via Ollama (Qwen/Qwen3-4B) | local LLM | Apache-2.0 (HF card read 2026-12-07; the licence text bundled in the Ollama model, `ollama show qwen3:4b --license`, is also Apache-2.0) | Ollama id `359d7dd4bcda`; HF rev `1cfa9a7208912126459214e8b04321603b3df60c` |

### Not used, and why

- **Public post-mortem collections** (for example lists of links to company write-ups): the linked articles are owned by each company, with no reuse licence. Not used.
- **Apache Hadoop wiki (cwiki.apache.org, space HADOOP2), e.g. NoRouteToHost, ConnectionRefused, UnknownHost,
  SocketTimeout, TroubleShooting** (checked 2026-12-05): pages exist, but no licence for the content is stated on
  the pages, the space home, https://cwiki.apache.org/, https://www.apache.org/licenses/ or
  https://infra.apache.org/cwiki.html. The only footer licence is Atlassian's licence for the Confluence software.
  ASF infra's FAQ says editors sign a CLA so copyright goes to the ASF; that is ownership, not a reuse licence.
  **Not copied into the corpus.** The demo may link to these pages (the Hadoop logs themselves cite the
  NoRouteToHost page). Could be revisited if the ASF or Hadoop dev list confirms a licence.
- **Apache JIRA issue pages (full text and comments)**: terms not verified. Not used. The issue *summaries* in the Apache-2.0 release notes cover part of this.

## LLM providers (terms checked 2026-12-03)

| Option | Cost | Data use | Status |
|---|---|---|---|
| Ollama (local) | 0 | Stays on the machine | **In use** (Ollama 0.40.19, qwen3:4b, 100% on GPU). JSON-schema structured outputs via `format`. |
| Groq API free plan | 0 | "By default, Groq does not retain customer data for inference requests" (console.groq.com/docs/your-data) | Free-plan limits table NOT extracted; the Developer-plan table shows e.g. gpt-oss-20b at 30 RPM / 1K RPD / 8K TPM / 200K TPD. Check the console before relying on it. |
| Google Gemini API free tier (**in use**, model `gemini-3.5-flash-lite`, chosen 2026-12-07: `gemini-2.5-flash` returned 404 "no longer available to new users"; `gemini-3.5-flash` and `gemini-3.7-flash` timed out) | 0 | Free tier: "Content used to improve our products". We send only public Loghub lines and Apache-2.0 Hadoop docs. | Per-model free limits are only shown inside AI Studio, not on the public page. A Google AI Pro (student) subscription does NOT cover API calls: per https://ai.google.dev/gemini-api/docs/google-ai-plans its developer benefits apply only inside the AI Studio web interface, and direct API use is billed and managed separately. |
