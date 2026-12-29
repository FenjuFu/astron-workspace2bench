# Initial real Spark-X2.6 × SkillHub pilot

Run date: 2026-12-29. Official XHToken Q4_K_M GGUF bytes were downloaded with pinned repository commits and matched HF LFS SHA-256 (see README and trace headers). CPU-only llama.cpp build b13799, AMD EPYC 9V74, 8 threads, ctx 8192, one parallel slot, reasoning disabled. Fixed seed 42, temperature 0, max 8 turns × 256 completion tokens. Same task and tools within each paired skill off/on comparison. The local service supplied token usage; wall and inference latency are observational, not a controlled throughput benchmark. No monetary cost calculated because local hardware/energy rates were not measured.

SkillHub CLI 0.3.3 installed global/completion-evidence-check@20261026.072319 from https://skill.xfyun.cn, exact digest recorded in skillhub.lock.json. Only SKILL.md text differs in each arm; the stable bounded tool harness has no shell or network functions. The skill is intentionally generic and has not been tuned against these fixtures.

## Pilot A: ledger task, v0.1.0 strict JSON

| Model | Skill | Full success | Score | Prompt tokens | Completion tokens | Inference seconds | Completion |
| --- | --- | --- | ---: | ---: | ---: | ---: | --- |
| 1.7B | Off | No | 0.75 | 3155 | 182 | 26.75 | Turn limit |
| 1.7B | On | No | 0.00 | 10242 | 51 | 16.53 | Turn limit |
| 4B | Off | No | 0.75 | 1535 | 94 | 20.34 | Finished |
| 4B | On | No | 0.75 | 6240 | 94 | 32.69 | Finished |

All 4 replayed exactly. The three partial outputs correctly selected invoice IDs and counts but summed approved cents incorrectly (2150, 1950, 1350; expected 2000). With skill enabled, 1.7B emitted Spark-native textual tool tags and empty responses unsupported by the strict JSON parser, producing no output. No accuracy improvement can be claimed.

## Pilot B: release task, v0.1.1 optional Spark textual-tag parser

| Model | Skill | Full success | Score | Prompt tokens | Completion tokens | Inference seconds | Completion |
| --- | --- | --- | ---: | ---: | ---: | ---: | --- |
| 1.7B | Off | No | 0.50 | 3390 | 223 | 15.65 | Turn limit |
| 1.7B | On | No | 0.50 | 10944 | 289 | 24.05 | Turn limit |
| 4B | Off | Yes | 1.00 | 1275 | 77 | 17.22 | Finished |
| 4B | On | Yes | 1.00 | 5040 | 78 | 28.22 | Finished |

All 4 replayed exactly; the two 4B runs completed every independent assertion and finish action. The compatibility parser is opt-in and processes one native tag with bounded arguments; it does not allow extra tools. Pilot B is on a different task, so differences between the two pilots cannot be attributed to the parser or skill.

## Interpretation and next steps

- 8 actual model runs, 8 successful independent replays, 2 full task successes and 0 provider errors. These are engineering validation counts, not a statistically representative accuracy ranking.
- This particular long verification skill increased cumulative prompt token usage on both models in both scenarios and did not improve score in any paired pilot. This does not establish that skills generally hurt; use focused, versioned skills matched to tasks and a pre-registered held-out suite.
- `observed-trajectories.jsonl` exports eight actual replay-verified trajectories with scores and status, without grader reference keys; all are evaluation artifacts, not approved training data.
- The 16-run scripted smoke test is in its own separate evidence file; never mix it into real-model success rates.
- Expand to real authorized workflows, source-group holdout, more trials and model/runtime verification. Current harness is a safe flat-file MVP, not a full Astron Agent/RPA runtime.
