---
name: workspace-data-checks
description: A reusable procedure for processing bounded local workspace tasks with evidence, output validation, and reproducible policy checks.
---
# Workspace data checks

1. List workspace files. Identify the data and policy inputs.
2. Read both files. Establish the required JSON keys, data types, sorting, and any threshold or precedence rules from the task and policy.
3. Derive the output from the inputs only. Check every record exactly once; verify counts reconcile and no ID is duplicated.
4. Write only the requested result.json, then read it back to confirm JSON validity, exact keys, value types, ordering and agreement with the policy.
5. Finish only when the result satisfies the stated requirements. If something is uncertain, inspect the source again.

Do not include specific fixture answers, acquire additional tools, run arbitrary code, modify source files or access external resources.
