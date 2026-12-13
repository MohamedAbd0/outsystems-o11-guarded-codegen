---
name: o11-reactive-engineering
description: Python generators that emit C# Model API lambdas for a native OutSystems 11 Reactive module, applied through the Service Studio MCP (applyModelApiCode). Use when writing, extending, testing or re-running a Python script that generates O11 edits (blocks, widgets, events, actions, labels, CSS), when turning a design or mock-up into native, reusable OutSystems components, when wiring a list-row button to a parent screen action, when action nodes come out stacked and need a tree layout, when generated elements need purpose names, when composing patch stages into one lambda, when reviewing a generator for over-building ("what can we cut"), or when checking a change against the module before merge and publish. Also for "python generator for OutSystems", "generate the lambda", "مولّد بايثون للـ OutSystems", "سكريبت بايثون يطلع lambda للموديول". For the raw Model API reference use servicestudio-mcp-oml; for reaching Studio on another machine use outsystems-remote-apply-and-test.
---

# O11 Reactive engineering

A generator is a Python file that prints one C# lambda, `eSpace => { ... }`. The Service Studio MCP runs that lambda against the open module with `applyModelApiCode`. Python owns the inputs, the quoting and the tests; the lambda owns the lookups, the guards and the edits. The generator itself never talks to Studio, so its output can be read, tested and checked before anything changes.

Answer in the user's language. Every example here uses a fictional music catalogue; keep real project names and evidence in the project, never in this skill.

## House rules

These five hold for everything a generator emits. They exist because generated modules are maintained by people in Service Studio afterwards, and every generated element is one more thing to maintain.

1. **Native only.** Build the design from OutSystems widgets, blocks, actions and the theme's CSS. Do not emit JavaScript nodes, Scripts or Advanced HTML. If a feature needs a browser capability with no native equivalent, stop, tell the user what is missing, and add custom code only after they agree.
2. **Build each component once and reuse it.** Check what already exists before creating anything. A visual group that appears twice, or that is a unit in its own right, becomes one block with typed inputs and events, placed wherever it is needed. Never copy a widget tree.
3. **Name everything after its job.** Every created element gets a short PascalCase name that says what it is for (`PlayButton`, `TogglePlay`, `IsPlaying`), never what it is (`Button2`, `Container1`). If and Assign nodes get a Label.
4. **Lay every action out as a tree.** Nodes created through the API all land on the same point. Arrange each action you add nodes to with `layout()`.
5. **Build the least that works.** Read what the change touches first, then stop at the first of these that holds:
   1. *Nobody asked for it.* Leave out blocks, inputs, events, actions, variables and CSS the request does not need, and say in one line what you left out and when to add it.
   2. *The module or one of its references already has it.* Place it or bind to it (rule 2).
   3. *A native widget or property does it.* Use that rather than an action or custom code (rule 1).
   4. *A shipped tool does it.* `tools/wire_button.py`, or a `lambda_kit` helper.
   5. *It is a one-off edit to a property or two.* Write the lambda by hand; it needs no generator.
   6. Otherwise write the smallest generator that does it: a targeted patch before a builder, and no option or stage that has a single use.

   Least applies to what gets built, never to how it is checked: guards, `require_resolved`, names and Labels, `layout()`, the offline test, the compile check, the dry run and the report all stay. When you simplify on purpose, leave a `# ponytail:` comment in the generator that names the limit and when to lift it.

`lambda_kit.lint()` checks rules 1, 3 and 4 on the emitted text. Rule 2 is a design decision: see [Native components](guides/native.md). Rule 5 cannot be read off the emitted text: the lean review in [Evidence and review](guides/evidence.md) checks it.

## The loop

1. **Look before writing.** Call `createSessionToken` once and `listApps` to confirm the module. Read the screen, block or action you will touch (`getScreen`, `getWebBlock`, `getClientAction`) and save `getValidationMessages` as the baseline. Then open an edit session with `startOmlEditSession` (when the server has that tool): every apply needs one, even a compile check. When the change builds UI, apply `tools/list_blocks.cs` to list the blocks you can reuse; it throws by design and saves nothing.
2. **Write the generator.** Start from [Writing generators](guides/generators.md) and `tools/lambda_kit.py`. For anything that creates UI or action flows, read [Native components](guides/native.md) and copy the shape of `examples/build_track_card.py`. For the common case of a list-row button that must call an action on the parent screen, `tools/wire_button.py` already does it from a JSON spec.
3. **Test offline.** Unit tests on the emitted text, and `lint()` must return nothing.
4. **Check against Studio without changing it.** Compile check, then dry run, then compare the dry run's diagnostics with the baseline. [Studio lifecycle](guides/studio.md) has the exact calls.
5. **Apply for real**, read the changed elements back, and compare again.
6. **Merge** when the user accepts the change. **Publish only when the user asks for it.**
7. **Test the published build** in a browser and report: what changed, which checks ran, which did not, and what was left out on purpose.

Stop and report as soon as a step fails. A guard that throws is the generator working: nothing was saved.

## What each check proves

| Check | Proves | Does not prove |
|---|---|---|
| Unit tests and `lint()` | Quoting, guard order, house rules, deterministic output | That a member or type exists |
| Compile check | Every member and type exists in this Studio version | That the lookups find anything |
| Dry run plus `verify_candidate.py` | The lambda runs on this module; which diagnostics it adds | What is saved, or how it behaves |
| Apply and read back | The saved candidate holds the change | What the user sees |
| Browser test on the published build | The behaviour | — |

Say which rung you reached. "Tests pass" is not "it works in the module".

## Tools

Run from this folder with Python 3.9+; nothing to install.

```sh
python3 tools/wire_button.py examples/music_button.json > patch.cs     # a ready generator, driven by a spec
python3 examples/build_track_card.py > patch.cs                        # a full builder to copy from
python3 tools/lambda_kit.py lint patch.cs                              # house rules and host contract
python3 tools/lambda_kit.py compile-check patch.cs > patch.compile.cs  # expect "COMPILED"
python3 tools/lambda_kit.py dry-run patch.cs > patch.dryrun.cs         # expect "DRYRUN"
python3 tools/verify_candidate.py before/ after/                       # new diagnostics, protected elements
python3 -m unittest discover -s checks -p 'test_*.py'                  # this skill's own tests
```

| File | Use |
|---|---|
| `tools/lambda_kit.py` | Import in every generator: quoting, lookups, guards, `layout()`, `combine()`, `lint()`, and the two wrappers |
| `tools/wire_button.py` | Button in a list row → block event → screen action on the parent. `--help` lists the spec fields |
| `tools/list_blocks.cs` | Lambda that reports every block in the module and its references |
| `tools/verify_candidate.py` | Compares two folders of raw MCP output: before and after |
| `examples/build_track_card.py` | Worked generator: a block built once, placed twice, an action laid out as a tree |

## Guides

Read only what the task needs.

| Task | Read |
|---|---|
| Any generator: file shape, quoting, guards, stages, deletion, tests | [Writing generators](guides/generators.md) |
| Turning a design into widgets, blocks, events and action flows | [Native components](guides/native.md) |
| Calling the MCP: sessions, compile check, dry run, apply, merge, publish, failures | [Studio lifecycle](guides/studio.md) |
| Comparing before and after, testing the published build, independent review, lean review (what to cut) | [Evidence and review](guides/evidence.md) |
| REST contracts, overlapping requests, files and media | [Runtime boundaries](guides/runtime.md) |

The `servicestudio-mcp-oml` skill holds the full Model API reference. Load it when you need a member this skill does not show; grep its `docs/` for the interface name rather than reading it through. If Studio runs on another machine, `outsystems-remote-apply-and-test` covers the connection.
