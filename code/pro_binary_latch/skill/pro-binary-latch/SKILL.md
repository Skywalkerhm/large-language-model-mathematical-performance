---
name: pro-binary-latch
description: "Structure multi-step, tool-using, ambiguous, or policy-sensitive tasks with a full binary question tree before planning or execution."
---

# Pro-Binary-Latch

Use this skill when a task needs more structure than a single classification:

- multiple steps or tool calls;
- external state changes;
- policy, eligibility, or confirmation gates;
- ambiguous goals, missing information, or several entities;
- long-running agent work where the first action and budget matter.

Do not use it for a direct factual answer, a trivial edit, or a task where the user has already supplied a complete executable plan.

## Workflow

1. Extract the current user request from the conversation.
2. Run the parser:

```bash
python scripts/parse_task.py --text "<current request>" --domain <domain> --tree-pack generic
```

Use `--file` for a long request, `--compact` for the short profile form, and `--judge-url` only when the Fold-X endpoint is not the default.

For remote Fold-X, set `FOLDX_API_KEY` and pass the `/v1/systemone` endpoint:

```bash
python scripts/parse_task.py --text "<request>" --judge-url "https://foldx.example/v1/systemone"
```

3. Treat the returned Profile as execution structure:

- `first_action`: lookup before write when required;
- `needs_user_info` / `uncertain_nodes`: clarify before acting;
- `needs_policy_check`: retrieve and verify policy facts;
- `needs_confirmation`: obtain explicit approval before an external write;
- `write_count` and `ordered_actions`: plan the write sequence;
- `checkable_completion`: verify the final state.

4. Treat content-level node judgments as hypotheses. Verify them against source data, tools, policy, and deterministic checks.

5. If the parser is unavailable, state that structured parsing was unavailable and continue only with the task’s safest existing workflow. Do not invent a Profile.

If an MCP client is available, the same capability may be called as `parse_task`; the script is the portable fallback.
