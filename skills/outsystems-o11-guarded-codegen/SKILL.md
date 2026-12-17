---
name: outsystems-o11-guarded-codegen
description: Python generators that emit C# Model API lambdas for a native OutSystems 11 Reactive or Mobile module, applied through the Service Studio MCP (applyModelApiCode). Use when writing, testing or re-running a Python script that generates O11 edits (blocks, widgets, events, actions, labels, CSS), when an O11 edit repeats or must be re-applied after a reset, when turning a design into native, reusable components, when wiring a list-row button to a parent screen action, when generated action nodes come out stacked and need a tree layout, when auditing a theme or unifying its CSS variables, when composing patch stages into one lambda, when reviewing a generator for over-building ("what can we cut"), or when checking a generated change before merge and publish. Also for "python generator for OutSystems", "مولّد بايثون للـ OutSystems", "سكريبت بايثون يطلع lambda للموديول". See servicestudio-mcp-oml for the raw Model API, outsystems-remote-apply-and-test for a remote Studio.
---

# OutSystems 11 guarded codegen

A generator is a Python file that prints one C# lambda, `eSpace => { ... }`. The Service Studio MCP runs that lambda against the open module with `applyModelApiCode`. Python owns the inputs, the quoting and the tests; the lambda owns the lookups, the guards and the edits. The generator itself never talks to Studio, so its output can be read, tested and checked before anything changes.

This skill is written for MCP contract 6, and what it emits also runs on the older contracts. The server states its own number in its instructions ([Studio lifecycle](guides/studio.md)).

Answer in the user's language. Every example here uses a fictional music catalogue; keep real project names and evidence in the project, never in this skill.

## House rules

These five hold for everything a generator emits. They exist because generated modules are maintained by people in Service Studio afterwards, and every generated element is one more thing to maintain.

1. **Native first, custom code as the last resort.** Build the design from OutSystems widgets, blocks, actions and the theme's CSS. A JavaScript node, a Script or Advanced HTML is accepted only when all of these hold:
   - The request needs it, and no widget, property, action, theme CSS, OutSystems UI block or referenced plugin does the job. "Shorter", "faster to write" and "I could not get the widget to work" are not reasons.
   - It does that one thing and nothing else. Everything around it stays native.
   - It sits in one block or one action, named after its job and reused from there.
   - The report names it and says why nothing native would do, before the user is asked to accept the merge.

   Loading a third-party library, or a Script that runs for the whole module, still needs the user's yes first.
2. **Build each component once and reuse it.** Check what already exists before creating anything. A visual group that appears more than once, or that has its own state or event, becomes one block with the typed inputs and events it uses, placed wherever it is needed. Never copy a widget tree.
3. **Name everything after its job.** Every created element gets a short PascalCase name that says what it is for (`PlayButton`, `TogglePlay`, `IsPlaying`), never what it is (`Button2`, `Container1`). If and Assign nodes get a Label.
4. **Lay every action out as a tree.** Nodes created through the API all land on the same point. Arrange each action you add nodes to with `layout()`. Ask before rearranging an action someone laid out by hand; if they say no, place only the new nodes ([Native components](guides/native.md), section 5).
5. **Build the least that works.** Read what the change touches first. For each element the change seems to need, stop at the first of these that holds:
   1. *Nobody asked for it.* Leave out blocks, inputs, events, actions, variables and CSS the request does not need, and say in one line what you left out and when to add it.
   2. *The module or one of its references already has it.* Place it or bind to it (rule 2).
   3. *A native widget or property does it.* Use that rather than an action or custom code (rule 1).

   Then, for the change as a whole, stop at the first of these:

   4. *A shipped tool does it.* `tools/wire_button.py`, or a `lambda_kit` helper.
   5. *It is a one-off edit to a property or two.* Write the lambda by hand; it needs no generator.
   6. Otherwise write the smallest generator that does it: a targeted patch for a change to what exists, a builder only for a block that is new, and no option that always gets the same value.

   Least applies to what gets built, never to how it is checked. A generator keeps its guards, `require_resolved`, names and Labels, `layout()` and offline tests. A hand-written lambda or a `wire_button` spec has no tests of its own, but still goes through `lint`, the compile check, the dry run and the report. When you simplify on purpose, leave a `# ponytail:` comment in the generator that names the limit and when to lift it.

`lambda_kit.lint()` checks rules 1, 3 and 4 on the emitted text. It also reports C# that contract 6 rejects, a new name nobody checked is free, an inline style and `GetUserId()` passed as an argument, after two patterns of OutSystems' Code Quality ([Native components](guides/native.md), section 7, says where this skill goes further than the page). Rule 2 is a design decision: see [Native components](guides/native.md). Rule 5 cannot be read off the emitted text: the lean review in [Evidence and review](guides/evidence.md) checks it.

## The loop

1. **Look before writing.** Call `createSessionToken` once and list the open modules (`listOpenModules`, or `listApps` on an older server) to confirm the module and its type; for a `Mobile` or `MobileLibrary` module read [Mobile modules](guides/mobile.md) too. Read the screen, block or action you will touch (`getScreen`, `getWebBlock`, `getClientAction`) and save `getValidationMessages` as the baseline. Then open an edit session with `startOmlEditSession` (when the server has that tool): every apply needs one, even a compile check. When the change builds UI, apply `tools/list_blocks.cs` to list the blocks you can reuse; it throws by design and saves nothing.
2. **Write the generator**, or less when rule 5 says so. Start from [Writing generators](guides/generators.md) and `tools/lambda_kit.py`. A change to what exists is a targeted patch, shaped like the example in that guide. A block that is wholly new follows `examples/build_track_card.py`; read [Native components](guides/native.md) first. A list-row button that must call an action on the parent screen needs only a JSON spec for `tools/wire_button.py`. Repeated CSS values become variables with `replace_each`, after an audit ([Theme](guides/theme.md)).
3. **Test offline.** Unit tests on the emitted text, and `lint()` must return nothing. Then read your own generator once for rule 5 and cut what you find (the lean review in [Evidence and review](guides/evidence.md)).
4. **Check against Studio without changing it.** Compile check, then dry run, then compare the dry run's diagnostics with the baseline. [Studio lifecycle](guides/studio.md) has the exact calls.
5. **Apply for real**, read the changed elements back, and compare again.
6. **Merge** when the user accepts the change. The vendor's skill merges as its default last step; with this one, wait for the user. **Publish only when the user asks for it.**
7. **Close the edit session** with `endOmlEditSession` once the change is merged or given up. It discards whatever was not merged.
8. **Report** what changed, which checks ran, which did not, and what was left out on purpose. If the change was published, test the published build in a browser first.

Stop and report as soon as a step fails. A guard that throws is the generator working: nothing was saved.

Stop earlier when the task says so. With no Studio connection, or when the user says not to touch Studio, do steps 2 and 3, write the lookups from what the user told you, and report that the offline rung is all that was reached, with steps 4 to 6 as what remains. A request for an audit only ends with its report: no generator ([Theme](guides/theme.md), section 2).

## What each check proves

| Check | Proves | Does not prove |
|---|---|---|
| `lint()` | None of the shapes it knows is in the text | That the lambda is right, or compiles |
| Unit tests | Quoting, guard order, deterministic output: what you wrote an assertion for | That a member or type exists |
| Compile check | Every member and type exists in this Studio version | That the lookups find anything |
| Dry run plus `verify_candidate.py` | The lambda runs on this module; which diagnostics it adds | What is saved, or how it behaves |
| Apply and read back | The saved candidate holds the change | What the user sees |
| Browser test on the published build | The behaviour in a browser | On a Mobile app: plugins, offline use, the sync, the installed app ([Mobile modules](guides/mobile.md), section 4) |

Say which rung you reached. "Tests pass" is not "it works in the module".

## Tools

Python 3.9+, nothing to install. Run the commands from your project folder, so the files they write land there and not in the skill. `$SKILL` stands for this folder.

```sh
python3 "$SKILL/tools/wire_button.py" "$SKILL/examples/music_button.json" > patch.cs  # a ready generator, driven by a spec
python3 "$SKILL/examples/build_track_card.py" > patch.cs                             # a full builder to copy from
python3 "$SKILL/tools/lambda_kit.py" lint patch.cs                                   # house rules and host contract
python3 "$SKILL/tools/lambda_kit.py" compile-check patch.cs > patch.compile.cs       # apply the output: Studio answers "COMPILED"
python3 "$SKILL/tools/lambda_kit.py" dry-run patch.cs > patch.dryrun.cs              # apply the output: Studio answers "DRYRUN"
python3 "$SKILL/tools/verify_candidate.py" before/ after/                            # new diagnostics, protected elements
python3 "$SKILL/tools/audit_styles.py" styles/ --base base.css                       # what is not unified in a theme
```

`before/` and `after/` are folders you fill from the MCP ([Studio lifecycle](guides/studio.md)); `examples/before` and `examples/after` are a pair that passes.

| File | Use |
|---|---|
| `tools/lambda_kit.py` | Import in every generator: quoting, lookups, guards, CSS edits, `layout()`, `combine()`, `lint()`, and the two wrappers |
| `tools/wire_button.py` | Button in a list row → block event → screen action on the parent. `--help` lists the spec fields |
| `tools/list_blocks.cs` | Lambda that reports every block in the module and its references |
| `tools/list_styles.cs` | Lambda that reports every style sheet and inline style in the module |
| `tools/audit_styles.py` | Audits that saved report: written-out values, variables, CSS outside the theme, inline styles |
| `tools/verify_candidate.py` | Compares two folders of raw MCP output: before and after |
| `examples/build_track_card.py` | Worked generator: a block built once, placed twice, an action laid out as a tree |

## Guides

Read only what the task needs. In the guides, *(checked)* marks a statement that was run on Service Studio 11 in December 2026, in memory with a final throw; confirm it with a dry run on another Studio version. *From the vendor reference* marks a statement taken from the vendor's skill and not run for this one.

| Task | Read |
|---|---|
| Any generator: file shape, quoting, guards, stages, deletion, tests | [Writing generators](guides/generators.md) |
| Turning a design into widgets, blocks, events and action flows; what Code Quality reports | [Native components](guides/native.md) |
| Auditing a theme, turning repeated values into variables, moving CSS into the theme | [Theme audit and unification](guides/theme.md) |
| Calling the MCP: sessions, compile check, dry run, apply, merge, publish, failures | [Studio lifecycle](guides/studio.md) |
| Comparing before and after, testing the published build, independent review, lean review (what to cut) | [Evidence and review](guides/evidence.md) |
| REST contracts, overlapping requests, files and media | [Runtime boundaries](guides/runtime.md) |
| A module whose `moduleType` is `Mobile` or `MobileLibrary`: local storage, sync, plugins, what a browser test leaves out | [Mobile modules](guides/mobile.md) |

The `servicestudio-mcp-oml` skill holds the full Model API reference. Load it when you need a member this skill does not show; grep its `docs/` for the interface name rather than reading it through. It is the vendor's skill, kept in step with the server at https://github.com/OutSystems/outsystems11-mcp, so an installed copy can be behind. It also covers what this skill leaves out: Traditional Web modules, the data model and server logic, the OutSystems UI block catalogue, opening and closing modules, and who last changed an element. If Studio runs on another machine, `outsystems-remote-apply-and-test` covers the connection.
