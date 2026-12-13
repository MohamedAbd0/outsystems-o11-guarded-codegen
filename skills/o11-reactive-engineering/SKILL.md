---
name: o11-reactive-engineering
description: Python generators that emit C# Model API lambdas for a native OutSystems 11 Reactive module, applied through the Service Studio MCP (applyModelApiCode). Use when writing, extending, testing or re-running a Python script that generates O11 edits (widgets, blocks, events, actions, Scripts/CSS, labels), when wiring a list-row button to a parent screen action, when composing several patch stages into one lambda, or when checking a candidate against its baseline before merge and publish. Also for "python generator for OutSystems", "generate the lambda", "مولّد بايثون للـ OutSystems", "سكريبت بايثون يطلع lambda للموديول". For the raw Model API reference use servicestudio-mcp-oml; for reaching Studio on another machine use outsystems-remote-apply-and-test.
---

# O11 Reactive engineering

Use one change request and one observable acceptance criterion as the unit of work. Respond in the user's language. This package uses an entirely fictional music catalogue. Keep project-specific names and evidence in the active project, outside this reusable skill.

## Choose the working path

| When the request concerns | Read |
|---|---|
| A design frame, widgets, blocks, actions, events or refactoring | [Native design and changes](guides/native.md) |
| Writing or extending a Python generator: quoting, guards, stages, deletion, tests | [Writing Python generators](guides/generators.md) |
| Model discovery, generating a patch, applying a candidate or release validation | [Studio lifecycle](guides/studio.md) |
| REST contracts, overlapping operations, media, file handling or cross-view state | [Runtime boundaries](guides/runtime.md), only the relevant section |
| Regression tests, bilingual presentation, repeatability or independent review | [Evidence and review](guides/evidence.md) |

For a read-only question, inspect only the relevant model elements and answer. For code changes, follow the workflow below. Use the installed O11 Model API contract and the live tool schemas for exact signatures; the `servicestudio-mcp-oml` skill carries that contract, so load it before writing C# when it is installed. Without it, [Studio lifecycle](guides/studio.md) lists the minimum rules. If Studio runs on another machine and `outsystems-remote-apply-and-test` is installed, use it for the connection and the published-site test. Consult the vendor O11 documentation if a version differs. The server runs inside Service Studio; target an open O11 Reactive module.

## Execute one change

1. Define the visible behavior, its state owner and the nearest existing native implementation. Record the module, target environment, Studio version, revision and baseline diagnostics when available. Identify manual actions and contracts that must survive the edit.
2. Map the design to native widgets, state, data, events and navigation. Use an existing block when its public behavior matches. Read the widget and action graph before selecting the edit scope.
3. Prefer a Python generator to emit a reviewable C# lambda; build it with `tools/lambda_kit.py` and [the generator guide](guides/generators.md). Keep inputs explicit, choose elements by ownership and stable identity, and preserve references. Separate generated content from manually maintained logic. Keep network actions outside the generator.
4. Inspect the emitted C#. Compare inputs, types, destinations, graph edges and side effects. Exercise the helper offline on clean, repeated and conflicting input. When a helper cannot represent the intended operation, extend and test it before applying its output.
5. Apply the reviewed lambda to a candidate using the live MCP contract. Inspect the candidate path, errors, changed graph and unaffected contracts. Compare normalized baseline and candidate evidence before merging. Reinspect the baseline if Studio changed during the work.
6. Merge when the change is accepted. Publish only when the user explicitly asks for it, and report a blocked publish as blocked. Identify the published revision or a verified build marker, then run the browser scenario on that build. A simulator, screenshot or static check proves only the property it observed.
7. Report the edited elements, checks run, remaining checks, and the observed revision. For a review workflow, let one agent own the model edits and give a second agent an independent, bounded test or review task.

## Rehearse offline

From this skill directory, run Python 3.9+ using the standard library:

```sh
python3 tools/wire_button.py examples/music_button.json > candidate.cs
python3 -m unittest discover -s checks -p 'test_*.py' -v
python3 tools/verify_candidate.py examples/baseline.json examples/candidate.json
```

`lambda_kit.py` gives the quoting, stage-composition and unique-marker helpers every generator needs. The `wire_button.py` generator wires an existing button to an existing single-input block event, then an existing instance to a single-input screen action. It covers one operation. The evidence checker compares normalized data, never raw OML. Its passing result requires separate live readback and browser verification. See [fixture contract and runtime checks](guides/evidence.md).
