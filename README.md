# o11-reactive-engineering

An agent skill for Claude Code and Codex: write Python generators that emit C# Model API lambdas for native OutSystems 11 Reactive modules, apply them through the Service Studio MCP, and check the result before merge and publish.

All examples use a fictional music catalogue. The skill contains no customer or project data.

## House rules the skill enforces

1. **Native only.** Widgets, blocks, actions and theme CSS. No JavaScript nodes or custom HTML without the user's approval.
2. **Build each component once and reuse it.** A design becomes blocks with typed inputs and events, placed wherever needed.
3. **Name everything after its job.** `PlayButton`, `TogglePlay`, `IsPlaying`; never `Button2`.
4. **Lay every action out as a tree.** Generated nodes are arranged, never left stacked.
5. **Build the least that works.** Nothing unrequested, reuse before building, a native property before an action, a hand-written lambda before a generator. Checks are never cut.

`lambda_kit.lint()` checks rules 1, 3 and 4 on the emitted code. Rule 5 has a review format in `guides/evidence.md`.

## What is inside

Everything lives in `skills/o11-reactive-engineering/`.

| Path | Purpose |
|---|---|
| `SKILL.md` | Entry point: the rules, the loop for one change, which guide to read |
| `guides/generators.md` | Writing a generator: quoting, guards, stages, deletion, tests |
| `guides/native.md` | Design to native widgets, reusable blocks, names, action flows |
| `guides/studio.md` | The MCP calls in order: compile check, dry run, apply, merge, publish, failures |
| `guides/evidence.md`, `guides/runtime.md` | Before/after comparison, browser tests, independent and lean review; runtime boundaries |
| `tools/lambda_kit.py` | Quoting, lookups, guards, tree layout, stage composition, lint, compile-check and dry-run wrappers |
| `tools/wire_button.py` | Generator: list-row button → block event → parent screen action |
| `tools/list_blocks.cs` | Lambda that lists every reusable block in the module and its references |
| `tools/verify_candidate.py` | Compares raw MCP output before and after a change |
| `examples/build_track_card.py` | Worked generator: a block built once, placed twice, an action laid out as a tree |
| `checks/` | Offline tests |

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

- 38 offline tests pass, including one that runs the example in `guides/generators.md`.
- Every C# template was run on Service Studio 11 through the MCP, in memory with a final throw, so nothing was saved: `wire_button.py` end to end (twice, to confirm a repeat changes nothing), the `build_track_card.py` builder, `layout()` on a flow with a For Each, a Switch, nested Ifs and an exception handler, `remove_client_action`, `find`, `require_unset`, `require_resolved` and `replace_once`. The lambdas three test agents wrote with the skill compiled there too, and the block-building stage of one ran (pointed at a flow that exists): its expressions resolved and it added no validation messages. The lookups of `list_blocks.cs` were run and the file compile-checked; the guide example was compile-checked.
- Statements marked *(checked)* in the guides were observed that way. Rows marked as coming from the API reference were not run.
- Not run: a real apply, merge and publish on a demo module; the Playwright example against a published screen.

## Related

Rule 5 and the lean review are adapted, in this skill's own words, from the [Ponytail](https://github.com/DietrichGebert/ponytail) plugin by DietrichGebert (MIT).

Works alongside the vendor Model API contract for the O11 MCP: [setup](https://success.outsystems.com/documentation/11/outsystems_mcp/get_started_with_outsystems_mcp/) · [contract](https://github.com/OutSystems/outsystems11-mcp).
