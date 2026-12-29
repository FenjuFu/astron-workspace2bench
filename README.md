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

**Evidence:** `evidence/scripted-smoke-summary.json` is a 16-run deterministic integration smoke test, **not model performance**. The locked SkillHub package was installed from the live registry. The scripted solver ignores skill instructions and emits no token/cost data; the 100% score only validates the plumbing. The small tasks are synthetic, not a held-out scientific benchmark.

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

The adapter exchanges strict JSON text actions, **not** native function calls; model may fail if it emits unsupported action syntax. It requires an endpoint accepting the common OpenAI fields (model, messages, temperature, max_tokens, seed, stream). Some servers ignore seed or use incompatible response shapes; document these conditions. Skill on/off uses identical budgets. Inputs and SKILL.md content go to the model endpoint, so use a local server for confidential data, or only explicitly authorized material.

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
