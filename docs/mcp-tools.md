# MCP tools and retrieval

The project includes a small MCP (Model Context Protocol) server so an AI assistant can query the results without touching the raw data or running its own SQL.

## Connect an assistant

Install the Python packages as in the [README](../README.md#run-it-yourself). Then give your MCP client this, with the path of your own copy:

```json
{
  "mcpServers": {
    "transport-evidence": {
      "command": "/path/to/gold-coast-transport-evidence/.venv/bin/python",
      "args": ["-m", "transport.server"],
      "env": { "PYTHONPATH": "/path/to/gold-coast-transport-evidence/src" }
    }
  }
}
```

In Claude Code you can run this from the project folder instead:

```sh
claude mcp add transport-evidence -e PYTHONPATH="$PWD/src" -- "$PWD/.venv/bin/python" -m transport.server
```

Then ask something like "How well did the top 20 squares do in 2025?" or "Which council squares come first, and on which roads?"

## What's there

Six read-only tools in `src/transport/server.py`:

- `shortlist_scores`: how many of the serious crashes in 2024 and 2025 each list caught, with intervals and the effect of ties. This is the main result.
- `shortlist`: the top 20 squares for all roads, council roads or state roads, with road names, road manager and crash counts.
- `inspect_area`: one square from the published top 40.
- `aggregate_stats`: crash counts for a period and severity.
- `quality_provenance`: data quality and limits.
- `search_documents`: a TF-IDF search over four short passages about the Queensland crash dataset and TMR road-safety pages. Two of the four are my summaries of the source, and their locator says "paraphrase". Results are labelled as untrusted source text, and withdrawn documents are excluded.

When a tool can't answer, it says why, so the assistant can ask again. Asking for 2019 returns "the data covers 2020–2024", and a wrong severity returns the valid ones.

The server has no general SQL, file or URL access. The project's own client (`src/transport/client.py`) adds a fixed list of allowed tools, a limit on argument size, at most six calls per request and a 60-second deadline. `PYTHONPATH=src .venv/bin/python -m transport.client` runs a short exchange, and `evidence/ai/mcp-smoke.json` has a recorded one.

## Evaluation

A fixed set of 30 cases (`evidence/ai/final-tool-cases.json`) runs over the real MCP transport. It covers correct counts, invalid periods and severities, SQL- and path-like inputs, out-of-range limits, unrelated questions and retrieval.

**Result: 29/30.** The first scoring run reported 17/30 because the scorer looked for the field `isError`, while MCP v2 returns `is_error`. Twelve calls had been correctly rejected by the server but were scored as failures. Both the original and corrected result files are kept, and `evidence/ai/scorer-amendment.json` records the correction.

The one failure is T29: a query mixing injection-style text with "crash coverage" didn't return the expected passage. The retriever wasn't tuned afterwards to make it pass.

Twelve of the cases should be refused. The scorer only looks for an error there, and until version 1.2.0 the server sent no reason with one. `tests/test_server.py` now starts the server and checks the reason in all twelve, along with the two result tools and the configuration above.

Rerunning these 30 cases is a regression check, not a fresh reliability estimate, because the cases are already known. Before running, a replay checks that the cases and documents match the originals recorded in `evidence/ai/system-freeze.json`. Reruns are saved under `evidence/ai/regressions/`: 5 October, 6 October (the reformatted v1.1.0 code) and 27 December (the six tools above). All three passed 29/30, with the same T29 failure.

## Not in this version

There's no live language model in this release, so there are no claims about generated answers, tool choice by a model, or answer quality. A next step would add a model, test it on a fresh set of held-out questions (ambiguous, conflicting, unsupported and injection cases), and compare any embedding-based retrieval against this TF-IDF baseline.
