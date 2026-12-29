# Real model results — snapshot-json-v1, 2026-12-29
200 runs = 50 identical synthetic tasks × 2 GGUF models × 2 conditions. Every
record contains a hash chain; run `python verify_evidence.py` to independently
rebuild workspaces, replay reads/writes/finish and recompute check scores. The
harness reads inputs, calls the model once and writes the model's JSON, so the
four recorded actions are not four model turns. This is a strict structured
output task benchmark, not a claim of autonomous Astron Agent/RPA execution.
Failures were retained. All 200 were provider-successful and replay-verified.
No paid API calls were made; local compute cost was not priced.

| Model | Skill | Full success | Mean field score | Input tokens | Output tokens | Mean inference latency |
|---|---|---:|---:|---:|---:|---:|
| 1.7B | off | 2/50 | 24.00% | 165.76 | 37.18 | 9.03s |
| 1.7B | compact | 2/50 | 27.33% | 189.76 | 39.88 | 9.32s |
| 4B | off | 7/50 | 40.33% | 165.76 | 39.66 | 18.23s |
| 4B | compact | 9/50 | 41.17% | 189.76 | 39.88 | 18.09s |

Original locked SkillHub file: 933 text tokens on both model tokenizers.
New local compact task-specific instructions: 23 text tokens (97.53% reduction
relative to original instruction text; actual no-skill to compact input overhead
is +24 tokens). The compact skill is a newly authored narrowed policy, not a
lossless replacement for the original general-purpose completion skill.
Do not compare these token counts to end-to-end total savings without controls.

Real OpenDCAI DataFlow 1.0.13: registry + OperatorABC + LazyFileStorage read all
200 replay-verified traces, selected 20 whose deterministic checks all passed.
180 excluded. All are benchmark evidence, `training_eligible=false`.
The selected file excludes reference answers; it must not be used to train
models then report metrics on this public benchmark.

Limitations: small synthetic task families and strict exact-key grading (e.g.,
some model responses use a descriptive prefix such as sorted_approved_ids
instead of approved_ids). No post-result prompt/grader tuning. No independent
held-out generalization claim. Latency is specific to this CPU, four slots and
cache behavior; actual RPA execution and gateway calls are separate.

## Matched full-Skill control (20 additional real inference calls)
First task per family (10 tasks per model). The pinned SkillHub file was
injected verbatim; see [summary and raw traces](../skill-full10/summary.json).
Both models' mean prompt tokens went from 1,105.4 (full) to 195.4 (compact),
an 82.32% reduction in whole input prompts on the matched subset. 1.7B mean
score fell from 43.33% to 27.50%; 4B increased from 35.00% to 37.50%;
the no-Skill 4B score was 41.67% on this subset. This small control does not
prove equivalence. Retain original instructions for quality-sensitive cases.
