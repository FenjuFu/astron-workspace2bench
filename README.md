# Astron Workspace2Bench

**用可重置、可回放、可自动评分的工作空间，评估小模型的 Skill 增强。**

An independent MVP for ModelScope AI Hackathon Tour 2027, topic 8.1. It is a research prototype, not an official Astron, Spark, SkillHub or ModelScope benchmark.

## Status / 当前状态

- Pure Python 3.10+ (standard library), deterministic task packs with provenance, version and digest.
- Bounded local tool harness: list/read/write result/finish; immutable inputs; no shell/network tools.
- Hash-chained JSONL execution evidence, exact observation/state replay and independent per-field automatic score.
- Same harness and task/budget/seed for Spark-X2.6-1.7B/4B × skill off/on.
- SkillHub CLI integration: install an exact remote version into a custom project directory, pin SHA-256, inject only the reviewed SKILL.md text (never execute third-party scripts).
- Record actual provider token usage, model response identity, inference latency, wall latency and optional operator-supplied USD prices.

**Evidence:** `evidence/scripted-smoke-summary.json` is a 16-run deterministic integration smoke test, **not model performance**. The locked SkillHub package was installed from the live registry. The scripted solver ignores skill instructions and emits no token/cost data; the 100% score only validates the plumbing. The small tasks are synthetic, not a held-out scientific benchmark. Initial live-model pilot evidence is separately labeled under `evidence/live-strict/`.

## Quick start — no API key, offline smoke test

```bash
python workspace2bench.py build --out tasks
python workspace2bench.py eval --backend scripted --tasks tasks --out runs/demo
python workspace2bench.py replay --task tasks/office-ledger-a.json \
  --trace runs/demo/1.7B-1-42-office-ledger-a/trace.jsonl
python -m unittest discover -s tests -v
```

`runs/demo/summary.json` and `summary.csv` contain the four groups; each run stores its trace, result, output and input copies. The runner refuses to overwrite an existing output directory.

## Install pinned SkillHub skill

The MVP uses a generic completion/evidence verification skill as the first exploratory treatment. It is not optimized for any specific fixture and is longer than the bundled skill; prompt token overhead is part of the comparison.

```bash
npm install -g @astron-team/skillhub@0.3.3
python workspace2bench.py install-skill global/completion-evidence-check \
  --version 20261026.072319 --registry https://skill.xfyun.cn \
  --directory .installed-skills/evidence
```

Review the installed SKILL.md before use. Verify installed digest against committed `skillhub.lock.json`. The CLI is not used during model execution. Only SKILL.md text is injected into the skill-enabled system prompt; no extra tools or answer keys. The package is not redistributed here.

```bash
python workspace2bench.py eval --backend scripted --tasks tasks \
  --skill .installed-skills/evidence/completion-evidence-check \
  --skill-lock skillhub.lock.json --out runs/skillhub-smoke
```

The bundled original `skills/workspace-data-checks/SKILL.md` is an optional local treatment; a real run with it must explicitly specify `--allow-local-skill` and is not a registry installation.

## Real Spark model evaluation

Use the official model weights via a compatible OpenAI chat-completions server (e.g. SGLang, llama.cpp, or Ollama OpenAI-compatible server). Supply the real model IDs served by the endpoint, exact weight revisions/digests, runtime version/quantization in the revision labels, and a common context/thinking setting for both models. Verify model identity/revision independently; the API cannot attest which weights are loaded.

```bash
export SPARK_BASE_URL=http://127.0.0.1:8080/v1
# For authenticated HTTPS server only, set SPARK_API_KEY securely in the environment.
python workspace2bench.py eval --backend openai --tasks tasks \
  --model-1-7b XHToken/Spark-X2.6-1.7B \
  --model-4b XHToken/Spark-X2.6-4B \
  --revision-1-7b '<exact weight SHA + runtime + quantization>' \
  --revision-4b '<exact weight SHA + runtime + quantization>' \
  --skill .installed-skills/evidence/completion-evidence-check \
  --skill-lock skillhub.lock.json \
  --seed 42 --repeats 1 --max-turns 12 --max-tokens 512 --out runs/spark
```

If hosting one model at a time, use `--only-model 1.7B` or `--only-model 4B` and a distinct output directory per run. For a narrow pilot use `--task-id office-ledger-a` (repeat flag for multiple task IDs).

Optional: `--prompt-price` and `--output-price` are USD per million tokens. Missing provider usage/pricing yields null rather than guessed values. Local inference cost is not automatically computed.

The default adapter exchanges strict JSON text actions, **not** API-native function calls. The optional `--protocol spark-json-tags` parser also accepts one bounded Spark-style textual tool tag (with the same tool restrictions); record this as a separate harness treatment. Model may still fail if it emits unsupported syntax. It requires an endpoint accepting the common OpenAI fields (model, messages, temperature, max_tokens, seed, stream). Some servers ignore seed or use incompatible response shapes; document these conditions. Skill on/off uses identical budgets. Inputs and SKILL.md content go to the model endpoint, so use a local server for confidential data, or only explicitly authorized material.

### Local CPU pilot (verified model weights)

Official GGUF checkpoints used in initial evidence:
- [Spark-X2.6-1.7B Q4_K_M @ 547ea7e](https://huggingface.co/XHToken/Spark-X2.6-1.7B-GGUF/tree/547ea7e236a6021ff027eab8e393f1bc38b6de81), SHA-256 `7abd9859c10924be3c583945456fa9b25d0569484876105a7b7376f7938fffb7`
- [Spark-X2.6-4B Q4_K_M @ 0a9d1b4](https://huggingface.co/XHToken/Spark-X2.6-4B-GGUF/tree/0a9d1b456a1d36262a7f2bf2196ca9458ce5b314), SHA-256 `91cb2811aebb47ac916aa619d27d4cdd7f4143106b7917accb8ead4cd7f5cbd9`

The tested runtime was [llama.cpp b13799](https://github.com/ggml-org/llama.cpp/releases/tag/b13799), CPU-only on AMD EPYC, 8 threads, context 8192, one slot, reasoning off. Both GGUF file checksums matched the repository LFS object SHA-256. Download these exact weights and the official runtime separately, then use:

```bash
LLAMA_SERVER=/path/to/llama-server \
SPARK_17_GGUF=/path/to/Spark-X2.6-1.7B-Q4_K_M.gguf \
SPARK_4_GGUF=/path/to/Spark-X2.6-4B-Q4_K_M.gguf \
TASK_ID=office-ledger-a PROTOCOL=json \
bash scripts/run-local-pilot.sh
```

This helper rejects checksum mismatches. Use `TASK_ID=dev-release-a PROTOCOL=spark-json-tags` for the separate compatibility pilot.

**Real strict pilot**: see [evidence/live-strict/summary.csv](evidence/live-strict/summary.csv) and four raw trace/result pairs in that directory. On one synthetic ledger task, 1.7B scored 0.75 without the skill and 0 with it; 4B scored 0.75 both ways. All runs replayed; no run reached full success. This is evidence of the measurement pipeline, not a model/SkillHub capability verdict. **Second, separate real pilot:** on the synthetic release task with the optional Spark-tag parser, both 4B arms scored 1.0 and finished, while both 1.7B arms scored 0.5 and reached the turn limit. See [pilot report](evidence/REPORT.md), [strict ledger summary](evidence/live-strict/summary.csv), [compatible release summary](evidence/live-compatible/summary.csv) and [eight observed trajectories](evidence/observed-trajectories.jsonl). The long generic skill increased input tokens and one run emitted unsupported Spark-native tags; the later bounded parser is a response to the harness compatibility issue, not a retroactive modification of the recorded run.

## Dataset export

```bash
python workspace2bench.py export-dataset --tasks tasks --traces evidence/live-strict \
  --out runs/strict-eval-dataset.jsonl --include-failures
```

Exports only independently replay-verified observed actions and feedback, with source identity, real/scripted backend, score and outcome. By default it excludes failed runs; `--include-failures` retains negative examples for evaluation. Never exports grader reference keys. Even successful real traces are only candidates for training review: all rows set `training_eligible=false` pending source separation, authorization and manual quality audit.

## Task construction and scoring

`tasks/*.json` contains four original CC0-1.0 synthetic task fixtures:
- office-ledger-a/b: filter invoices by policy, aggregate sums/counts, sorted IDs.
- dev-triage-a: classify issue records with precedence, check coverage and order.
- dev-release-a: verify release checks, identify failed checks, version and boolean status.

TaskSpec:

| Field | Definition |
| --- | --- |
| schema, id, family | Versioned identity and family for grouping/splits |
| source | Origin, licensing, and authorization metadata |
| prompt | User task instruction |
| files | Flat bounded UTF-8 starting files |
| output | Fixed result.json |
| checks | Independent JSON field equality assertions and positive integer weights |

To build a custom manifest from reviewed JSON specs with the same schema:

```bash
python workspace2bench.py build --specs my-task-a.json my-task-b.json --out custom-tasks
```

The tool copies only input files to a fresh directory. Grader checks remain outside the model prompt. Field checks distinguish types (e.g. false vs 0); score = earned / total weight. Full success requires all checks and an explicit finish action. Outputs can use alternative reasoning paths while producing the same validated result. Each run records provider errors, turn-limit failures, malformed outputs (through grade), and score evidence.

Replay does **not** call the model. It verifies sequence, hash chain, each observation, before/after file digest, final score and finish status in a fresh workspace. A hash chain is tamper-evident against accidental edits, not authentication against a fully rewritten artifact: external signed hashes are a later enhancement.

## Architecture

```mermaid
flowchart LR
  A[TaskSpec + policy + inputs] --> B[Fresh workspace]
  S[Versioned SkillHub SKILL.md] --> H[Same bounded agent harness]
  M[Spark 1.7B / 4B] <--> H
  B <--> H
  H --> T[JSONL trace + artifacts]
  B --> G[Independent weighted scorer]
  T --> R[Offline replay in fresh workspace]
  G --> Q[Group score, tokens, latency, cost]
  R --> Q
```

## Roadmap to competition-grade submission

1. Recruit real open-source/authorized workflows and expand to multi-step, cross-tool tasks. Record provenance, licenses, source revisions, and reference outputs. Split by source/family before experimentation; never claim generalization from these four fixtures.
2. Add bounded Astron Agent/RPA/MCP adapters, dependency/container snapshots, and richer checks (e.g. tests, actual artifacts) once threat model and environment reset are defined. Current harness is an independent minimal adapter; does **not** yet integrate Astron runtime or execute arbitrary scripts.
3. Run multi-seed real-model matrix with independently verified checkpoint hashes, runtime configuration, comparable hardware, and complete logs. Study accuracy/latency/tokens relative to the skill-free baseline. Add per-task family error classes and confidence intervals.
4. Publish authorized task assets and evidence to ModelScope; cross-link both project pages and explore OpenDCAI DataFlow adapter.

## References

- [Spark-X2.6 official repository](https://github.com/XHToken/Spark-X2.6)
- [Spark-X2.6 model collection](https://huggingface.co/collections/XHToken/spark-x26)
- [SkillHub](https://github.com/iflytek/skillhub) · [CLI guide](https://github.com/iflytek/skillhub/blob/main/docs/skillhub/en/guide/cli.md)
- [Astron Agent](https://github.com/iflytek/astron-agent) · [Astron RPA](https://github.com/iflytek/astron-rpa)
- [OpenDCAI DataFlow](https://github.com/OpenDCAI/DataFlow)
- [AI Hackathon Tour 2027](https://modelscope.cn/active/AIHT2027)

Code: Apache-2.0. Original synthetic fixture data in tasks/: [CC0-1.0](https://creativecommons.org/publicdomain/zero/1.0/). External skills/models retain their own licenses. See LICENSE.

---

## v0.2 — 50-task expansion (2026-12-29)

**Dataset:** [ModelScope · Astron Workspace2Bench](https://modelscope.cn/datasets/modelscope_mp_145758992/astron-workspace2bench) · [50 synthetic TaskSpecs](assets/tasks-v2.jsonl) · [manifest](assets/manifest-v2.json) (CC0-1.0).

50 tasks, 10 families × 5 (ledger, issue triage, release, inventory, support,
expense, data cleaning, automation, access review, content operations).
The prior interactive tool-use pilot remains separate. The new controlled
**snapshot-json-v1** benchmark is one model inference per task: deterministic
harness read → Spark JSON output → harness write → deterministic grade and
hash-chained replay. It is not autonomous agent tool use.

```bash
python bench50.py build
python -m unittest discover -s tests -v
python verify_evidence.py
# Full reproduction: set LLAMA_SERVER, SPARK_17B_GGUF, SPARK_4B_GGUF
bash scripts/run_bench50.sh
```

**200 genuine local model calls, 200 independently verified traces.** See
[evidence/bench50](evidence/bench50/README.md) for full results and four raw
trace packs. 4B: 7/50 → 9/50 strict pass with compact Skill; 1.7B: 2/50 → 2/50.
Mean field scores: 1.7B 24.00% → 27.33%, 4B 40.33% → 41.17%. No
provider errors. Strict grading and weak absolute scores are retained.

**Token optimization:** original pinned public SkillHub instruction text
(933 tokens) versus [new local compact evidence-check Skill](skills/optimized-evidence-check/SKILL.md)
(23 tokens), 97.53% instruction-only reduction. Actual compact prompt overhead
versus off: +24 tokens; do not conflate instruction savings with total usage.
The original SkillHub installation and lockfile remain available for separate
full-skill controls.

### Astron Agent / Astron RPA workflow adapter (contract-tested)

`integrations.py` uses the official [published workflow gateway](https://github.com/iflytek/astron-agent/blob/main/docs/guide/integration.md)
(`POST /workflow/v1/chat/completions`, `Bearer application-key:application-secret`).
Deploy a **published** Agent workflow with `query` input that returns the JSON
output; for RPA use a separate published workflow containing the actual
[Astron RPA](https://github.com/iflytek/astron-rpa) node. Each call uses a fresh
session and stores the workflow run receipt in a replayable trace. A successful
receipt alone does not prove RPA actions; retain node logs on the deployment.
No credentials are committed. These routes were tested against the documented
HTTP contract with mocks; actual gateway / Windows RPA execution is pending
configuration of a published workflow and runtime.

```bash
# Export these securely in your own terminal, never commit them:
# ASTRON_BASE_URL, ASTRON_API_KEY, ASTRON_API_SECRET
# ASTRON_FLOW_ID, ASTRON_RPA_FLOW_ID
python integrations.py astron --route agent --task office-ledger-a --out runs/agent-example
python integrations.py astron --route rpa --task office-ledger-a --out runs/rpa-example
```

### OpenDCAI DataFlow pipeline (real integration verified)

```bash
pip install -r requirements-dataflow.txt
python integrations.py dataflow --runs runs/bench50 --out runs/dataflow-selected.jsonl
```

The official [DataFlow](https://github.com/OpenDCAI/DataFlow) package v1.0.13
registered `WorkspaceReplayQualityFilter` and executed using real
`LazyFileStorage`. 200 input traces, 20 full-pass outputs, 180 excluded.
This is a **quality-reviewed benchmark evidence export**, not a training set.
All rows explicitly set `training_eligible=false`. The project must add
separate licensed workflow sources, task splits and review before constructing
training data, and never train on public evaluation answer keys.

Matched 10-task-per-model full-Skill control: 20 additional real calls,
replay-verified. Full → compact mean input tokens **1,105.4 → 195.4** (82.32%
whole-prompt reduction). 1.7B mean score 43.33% → 27.50%; 4B 35.00% →
37.50%. This quality tradeoff is not a universal win. See the
[matched control results](evidence/skill-full10/summary.json).
