# o11-reactive-engineering

An agent skill for Claude Code and Codex: write Python generators that emit C# Model API lambdas for native OutSystems 11 Reactive modules, apply them through the Service Studio MCP, and check the result before merge and publish.

All examples use a fictional music catalogue. The skill contains no customer or project data.

## What is inside

| Path | Purpose |
|---|---|
| `skills/o11-reactive-engineering/SKILL.md` | Entry point: the workflow for one change, and which guide to read |
| `guides/generators.md` | How to write a generator: quoting, guards, stages, safe deletion, tests, live dry run |
| `guides/native.md`, `studio.md`, `runtime.md`, `evidence.md` | Native UI and events, the Studio lifecycle, runtime boundaries, evidence and review |
| `tools/lambda_kit.py` | Quoting, stage composition and unique-marker helpers |
| `tools/wire_button.py` | Generator: list-row button → typed block event → parent screen action |
| `tools/verify_candidate.py` | Compares baseline and candidate evidence, including diagnostics by identity |
| `checks/`, `examples/` | Offline tests and fixtures |

## Install

Claude Code (personal):

```bash
cp -R skills/o11-reactive-engineering ~/.claude/skills/
```

Codex:

```bash
cp -R skills/o11-reactive-engineering ~/.agents/skills/
```

## Test

Python 3.9+, standard library only:

```bash
cd skills/o11-reactive-engineering && python3 -m unittest discover -s checks -p 'test_*.py' -v
```

## Verification status

- 24 offline tests pass, including one that runs the example in `guides/generators.md`.
- Every C# template (`wire_button.py`, `replace_once`, the guide example) compiles on Service Studio 11 through the MCP. Checked with lambdas that throw before any edit, so nothing was saved.
- The model behaviours the templates rely on were confirmed the same way and are listed in `guides/generators.md` under "Checking against Studio".
- Not yet done: a full apply, merge and publish on a demo module, with the Playwright example run against the published screen.

## Related

Works alongside the vendor Model API contract for the O11 MCP: [setup](https://success.outsystems.com/documentation/11/outsystems_mcp/get_started_with_outsystems_mcp/) · [contract](https://github.com/OutSystems/outsystems11-mcp).
