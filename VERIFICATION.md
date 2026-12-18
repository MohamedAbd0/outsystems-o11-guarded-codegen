# What was tested, and what was not

The detailed record behind the summary in the [README](README.md#what-was-tested).

File names are relative to `skills/outsystems-o11-guarded-codegen/`. Every run on Service Studio ended in a `throw`, so nothing was saved. In the guides, *(checked)* marks a statement that was observed this way; rows marked as coming from the API reference, and statements marked "from the vendor reference", were not run.

## Not run

- A real apply, merge and publish on a demo module.
- Anything on a contract 6 server.
- `append_once` refusing a second run after a merge.
- A merge of `replace_each`, and reading it back.
- The theme tools on a Mobile module or an OutSystems UI 3 theme.
- The Playwright example against a published screen.
- OutSystems' Code Quality on a generated module.
- A comparison of working with the skill and without it.

## Offline

110 tests pass. They include:

- The examples in `guides/generators.md` and `guides/theme.md`, run as written.
- The exit code of each command line.
- The C# of `replace_each`, `replace_once`, `append_once` and `layout()`, compiled and run under Mono. These are skipped where `csc` and `mono` are missing.

## Current version, written for contract 6

Run on 17 December 2026 on Service Studio 11.55.100 (MCP contract 2), on one real Reactive module:

| What | Result |
|---|---|
| The whole `build_track_card.py` output, on a fixture screen | No new error; two instances placed and bound |
| `layout()` | Ran on that action and on a flow with a For Each |
| `list_styles.cs` | The same report as before the rewrite |
| `replace_each` with `append`, on the theme | Dry run passed |

That server still accepted `while` and stored lambdas, so it did not test the smaller C# of contract 6. Two offline checks stand in for that:

- **The vendor's C# checker.** Every lambda the skill ships or emits passed the one that comes with Service Studio 11.55.100. It compiles against the real Model API and rejects loops, local functions and stored lambdas, as contract 6 is documented to.
- **`layout()` against its earlier version**, the one that had run on Studio. Both gave the same positions on 294 random flows whose loops are left only through the For Each itself. A loop left from its body was checked on a single flow.

## Earlier version, before the rewrite for contract 6

What the section above does not name was not run again after the rewrite.

**Generators and helpers, on Service Studio 11**

| What | Result |
|---|---|
| `wire_button.py`, end to end | A repeat run passes. Refused: a button or handler that already passes a different value, and a row value that does not resolve |
| `build_track_card.py`, on a fixture screen | Six action nodes on six different points; two instances placed and bound |
| `layout()` | Ran on a flow with a For Each, a Switch, nested Ifs and an exception handler |
| `remove_client_action`, `find`, `require_unset`, `require_resolved` | Ran |
| `replace_once` | Ran on a block's style sheet; on a theme it only compiled |
| `append_once` | Compiled and ran on a theme in a dry run |
| `list_blocks.cs` | Its lookups ran; the file was compile-checked |
| The example in `guides/generators.md` | Compile-checked |
| `verify_candidate.py`, on real MCP output | Listed the `InvalidIconLibrary` error the validator reports after any theme style-sheet write; refused runs that did not finish (exit code 2) |

A theme's style sheet does not read back inside the lambda that wrote it. That is why the guides allow one write per theme per lambda, and `lint` reports a second.

**Theme tools, on one real Reactive module with a classic theme**

| What | Result |
|---|---|
| `list_styles.cs` | Returned the whole 51 kB theme, one inline style, and a block and a screen style sheet set in memory for the test |
| `audit_styles.py` | Read that report; its counts matched a separate search |
| `replace_each` | On a block's sheet it read back as `replaced()` predicts. On the theme it passed a dry run with 20 equal declarations in one write |

**Mobile, on a newly created module with no screens of its own**

| What | Result |
|---|---|
| A generator built with `lambda_kit`: a local entity, a screen reading it through a local aggregate with a record limit, a List, an empty-state If, and a button whose screen action calls `TriggerOfflineDataSync` | Passed `lint`, the compile check and the dry run with no new error. One new warning: the new screen kept only the Registered role, and the module had no other role to give it |
| `list_blocks.cs` | Ran unchanged |

Nothing was merged, published or run on a device. The rest of `guides/mobile.md` comes from OutSystems' Code Quality page and mobile documentation.

**Lambdas that test agents wrote with the skill**

Those for the label, new-block and second-screen tasks compiled on Studio. The row-button task's lambda is `wire_button.py`'s own output.
