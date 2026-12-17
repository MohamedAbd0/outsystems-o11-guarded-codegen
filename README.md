# outsystems-o11-guarded-codegen

An agent skill for Claude Code and Codex: write Python generators that emit C# Model API lambdas for native OutSystems 11 Reactive and Mobile modules, apply them through the Service Studio MCP, and check the result before merge and publish.

Written for MCP contract 6. The lambdas use only the C# that contract accepts, which the older contracts accept too.

All examples use a fictional music catalogue. The skill contains no customer or project data.

## What you get

**The module stays safe**

- Mistakes surface before anything is saved: offline tests and `lint`, then a compile check and a dry run on Studio.
- Work someone did by hand is not overwritten. A guard compares the old value first and stops the patch when it differs.
- A second run never quietly creates `PlayButton2`: it changes nothing, or it refuses. `lint` reports a new name that nothing checks, nodes apart.
- Merge waits for the user to accept the change. Publish happens only when the user asks.

**The result reads like a developer built it**

- Native widgets, blocks and actions first. JavaScript or custom HTML is the last resort, kept small and named in the report. `lint` reports both, and inline styles.
- A component is built once as a block and placed wherever it is needed. One lambda lists the blocks the module already has.
- Every element is named after its job, and every action flow is laid out as a tree with labelled If and Assign nodes.
- Text in two languages is quoted correctly for both C# and OutSystems expressions.

**Less to write and less to review**

- A change is a small Python file kept in Git. Running it again prints the same lambda, so it can be re-applied after a reset.
- Ready tools: a row button wired to a block event and a screen action, a before/after comparison of Studio's diagnostics, and helpers for quoting, guards, CSS edits and layout.
- A review format that hunts only for what to delete.
- A theme audit: which colours, sizes and variables are not unified, where each one is, and one guarded edit that swaps the repeated values.
- Python standard library only, and the same folder works in Claude Code and Codex.

**Reports you can trust**

- The agent reports which check it reached and which it did not run. "Tests pass" is not presented as "it works in the module".

This list says what the skill does. No test here compares it with working without it: see [Verification status](#verification-status).

## How one change goes

Each check runs before the next step can change more. A check that fails sends the work back to the generator, and nothing below it runs.

```mermaid
flowchart TD
    request["Design or change request"] --> generator["Python generator<br/>prints one C# lambda"]
    subgraph offline["On your machine: Studio is not touched"]
        tests["Unit tests and lint<br/>catch: quoting, guard order, house rules"]
    end
    subgraph unsaved["On Studio: nothing is saved"]
        compile["Compile check<br/>catches: a member or type that does not exist"]
        dryrun["Dry run and before/after comparison<br/>catches: a lookup that finds nothing, new errors"]
    end
    subgraph session["Edit session: saved as a candidate, can still be discarded"]
        apply["Apply and read back<br/>catches: a change that did not save as intended"]
    end
    subgraph module["The module"]
        merge["Merge<br/>only when the user accepts"]
        publish["Publish and browser test<br/>only when the user asks"]
    end
    generator --> tests --> compile --> dryrun --> apply --> merge --> publish
```

The diagram shows the order of the checks. On a Mobile app the browser test leaves out plugins, offline use, the sync and the installed app. It is not a measured result: see [Verification status](#verification-status) for what was run.

## House rules the skill enforces

1. **Native first.** Widgets, blocks, actions and theme CSS. JavaScript or custom HTML only for what nothing native does: one small piece, in one named place, explained in the report. A third-party library or a module-wide Script needs the user's approval first.
2. **Build each component once and reuse it.** A design becomes blocks with typed inputs and events, placed wherever needed.
3. **Name everything after its job.** `PlayButton`, `TogglePlay`, `IsPlaying`; never `Button2`.
4. **Lay every action out as a tree.** Generated nodes are arranged, never left stacked.
5. **Build the least that works.** Nothing unrequested, reuse before building, a native property before an action, a hand-written lambda before a generator. Checks are never cut.

`lambda_kit.lint()` checks rules 1, 3 and 4 on the emitted code. It also reports C# that contract 6 rejects, a new name nobody checked is free, an inline style and `GetUserId()` passed as an argument, after two patterns of OutSystems' Code Quality; the page names a style set as an extended property, and counting `CustomStyle` too is this skill's own reading. Rule 5 has a review format in `guides/evidence.md`.

## What is inside

Everything lives in `skills/outsystems-o11-guarded-codegen/`.

| Path | Purpose |
|---|---|
| `SKILL.md` | Entry point: the rules, the loop for one change, which guide to read |
| `guides/generators.md` | Writing a generator: quoting, guards, stages, deletion, tests |
| `guides/native.md` | Design to native widgets, reusable blocks, names, action flows |
| `guides/studio.md` | The MCP calls in order: compile check, dry run, apply, merge, publish, failures |
| `guides/mobile.md` | Mobile modules: local storage, sync, plugins, what a browser test leaves out |
| `guides/theme.md` | Theme audit, turning repeated values into variables, moving CSS into the theme |
| `guides/evidence.md`, `guides/runtime.md` | Before/after comparison, browser tests, independent and lean review; runtime boundaries |
| `tools/lambda_kit.py` | Quoting, lookups, guards, CSS edits, tree layout, stage composition, lint, compile-check and dry-run wrappers |
| `tools/wire_button.py` | Generator: list-row button → block event → parent screen action |
| `tools/list_blocks.cs` | Lambda that lists every reusable block in the module and its references |
| `tools/list_styles.cs` | Lambda that reports every style sheet and inline style in the module |
| `tools/audit_styles.py` | Reports what is not unified in that saved report: JSON, offline |
| `tools/verify_candidate.py` | Compares raw MCP output before and after a change |
| `examples/build_track_card.py` | Worked generator: a block built once, placed twice, an action laid out as a tree |
| `checks/` | Offline tests |
| `evals/` | Six test tasks for the skill, and the files two of them read |

## Install

Claude Code (personal):

```bash
cp -R skills/outsystems-o11-guarded-codegen ~/.claude/skills/
```

Codex:

```bash
cp -R skills/outsystems-o11-guarded-codegen ~/.agents/skills/
```

## Test

Python 3.9+, standard library only:

```bash
cd skills/outsystems-o11-guarded-codegen && python3 -m unittest discover -s checks -p 'test_*.py' -v
```

## Verification status

- 110 offline tests pass, including ones that run the examples in `guides/generators.md` and `guides/theme.md`, tests of each command line's exit code, and ones that compile and run the C# of `replace_each`, `replace_once`, `append_once` and `layout()` under Mono (skipped where `csc` and `mono` are missing).
- The contract 6 version was run on 17 December 2026 on Service Studio 11.55.100 (contract 2), on one real Reactive module, in memory with a final throw, so nothing was saved: the whole `build_track_card.py` output on a fixture screen (no new error, two instances placed and bound), `layout()` on that action and on a flow with a For Each, `list_styles.cs` (the same report as before the rewrite), and `replace_each` with `append` as a dry run on the theme. No contract 6 server was available; that server still accepted `while` and stored lambdas, so it did not test the smaller C#. Every lambda the skill ships or emits passed the C# checker that comes with Service Studio 11.55.100, which compiles against the real Model API and rejects loops, local functions and stored lambdas as contract 6 is documented to. `layout()` gave the same positions as the version that was run on Studio on 294 random flows whose loops are left only through the For Each itself; one left from its body was checked on a single flow.
- The points below were run on the version before that rewrite, and what the point above does not name was not run again. Every C# template was run on Service Studio 11 through the MCP, in memory with a final throw, so nothing was saved: `wire_button.py` end to end (a repeat run passes; a button or handler that already passes a different value, and a row value that does not resolve, are refused), the whole `build_track_card.py` output on a fixture screen (six action nodes on six different points, two instances placed and bound), `layout()` on a flow with a For Each, a Switch, nested Ifs and an exception handler, `remove_client_action`, `find`, `require_unset`, `require_resolved` and `replace_once` (on a block's style sheet; on a theme it compiled). The lookups of `list_blocks.cs` were run and the file compile-checked; the guide example was compile-checked.
- `append_once` compiled and ran on a theme in a dry run. A theme's style sheet does not read back inside the lambda that wrote it, so the guides allow one write per theme per lambda and `lint` reports a second.
- The theme tools, on one real Reactive module with a classic theme, nothing saved: `list_styles.cs` returned the whole 51 kB theme, one inline style, and a block and a screen style sheet set in memory for the test; `audit_styles.py` read it, and its counts matched a separate search; `replace_each` ran on a block's sheet and read back as `replaced()` predicts, and passed a dry run on the theme with 20 equal declarations in one write.
- `verify_candidate.py` was run on real MCP output: a baseline against a dry run (it listed the `InvalidIconLibrary` error the validator reports after any theme style-sheet write) and runs that did not finish (refused, exit code 2).
- The lambdas that test agents wrote with the skill for the label, new-block and second-screen tasks compiled on Studio. The row-button task's lambda is `wire_button.py`'s own output.
- Statements marked *(checked)* in the guides were observed that way. Rows marked as coming from the API reference were not run.
- On a newly created Mobile module with no screens of its own, in memory with a final throw: a generator built with `lambda_kit` (a local entity, a screen reading it through a local aggregate with a record limit, a List, an empty-state If, and a button whose screen action calls `TriggerOfflineDataSync`) passed `lint`, the compile check and the dry run with no new error (one new warning: the new screen kept only the Registered role, and the module had no other role to give it), and `tools/list_blocks.cs` ran unchanged. Nothing was merged, published or run on a device; the rest of `guides/mobile.md` comes from OutSystems' Code Quality page and mobile documentation.
- Not run: a real apply, merge and publish on a demo module; `append_once` refusing a second run after a merge; a merge of `replace_each` and its read-back; the theme tools on a Mobile module or an OutSystems UI 3 theme; the Playwright example against a published screen.

## Related

`guides/theme.md` points at OutSystems' own [`osui-theme-migration`](https://github.com/OutSystems/outsystems-ui) skill (BSD-3-Clause) for moving an app to OutSystems UI 3; nothing is copied from it.

Rule 5 and the lean review are adapted, in this skill's own words, from the [Ponytail](https://github.com/DietrichGebert/ponytail) plugin by DietrichGebert (MIT).

Statements marked "from the vendor reference" restate, in this skill's own words, the OutSystems skill [`servicestudio-mcp-oml`](https://github.com/OutSystems/outsystems11-mcp) (MIT) as of its 16 December 2026 version (contract 6). They were not run for this skill.

Section 7 of `guides/native.md` names patterns from OutSystems' [Code Quality patterns page](https://success.outsystems.com/documentation/11/monitoring_and_troubleshooting_apps/manage_technical_debt/code_analysis_patterns/), read in December 2026. `lint` covers two of them; Code Quality itself was never run on a generated module. `guides/mobile.md` names the Mobile patterns from the same page, and points at OutSystems' pages on [mobile best practices](https://success.outsystems.com/documentation/best_practices/development/outsystems_mobile_best_practices/) and [offline sync](https://success.outsystems.com/documentation/11/building_apps/data_management/mobile_performance_strategies_and_offline_optimization/implementing_offline_sync/), which were read only as summaries. The notes on data-view states, accessibility and looking for OutSystems UI patterns first were prompted by two community skills, [arafet-zouari/Outsystems_Skills](https://github.com/arafet-zouari/Outsystems_Skills) and [byahkby/outsystems-mcp-development](https://github.com/byahkby/outsystems-mcp-development): ideas only, in this skill's own words.

Works alongside the vendor Model API contract for the O11 MCP: [setup](https://success.outsystems.com/documentation/11/outsystems_mcp/get_started_with_outsystems_mcp/) · [contract](https://github.com/OutSystems/outsystems11-mcp).

## License

[MIT](LICENSE)
