# Evidence and review

## Compare candidates offline

The JSON fixtures are intentionally small, invented canonical representations. `verify_candidate.py` accepts the same schema for baseline and candidate. Build a project-specific exporter or inspect the relevant elements through the installed MCP reads. There is no bundled OML parser. Use stable model keys from readback where available. A synthetic key proves the comparison algorithm only.

Both files name the same module and base revision. Each lists protected elements by stable key. Capture the element kind, typed parameters, keyed nodes including their expressions or other properties, directed edges with their branch ports, and named bindings including destination identity and arguments. Sort arrays consistently when their order has no meaning. Represent ordered semantics explicitly. List only unchanged/manual elements in the protected set; record intentionally modified elements separately in the change diff. Missing protected elements are failures. Diagnostics carry element, rule, severity and detail. From the MCP `validationMessages` these are `ownerKey` (fall back to `ownerPath`), `id`, `type` and `detail`; normalize unstable formatting consistently before comparing. Report introduced warnings as warnings and introduced errors as failures.

Offline acceptance: the bundled clean pair passes. Changing a protected destination or a manual node expression fails. Replacing a baseline error with a different error at the same count fails. Passing this comparator does not establish fixture completeness or a successful publish.

## Check the actual build

Record baseline, candidate, merge and publish evidence separately. Attach the inspected revision, protected-element comparison, TrueChange results, browser URL/environment label and verified build marker where available. Never present a test that ran against fixture HTML as a published O11 test.

For the music example, prepare two distinct catalogue entries with observable identifiers. Click the second item's preview and assert the expected track. For a stale-response test, delay a request for track A, navigate to B, finish B, then release A. Where the application enforces single flight, navigation or cancellation must start a genuinely separate operation. Assert that B and its controls remain current. Record the failing trace and exact request order.

For localization, compare the same known revision, viewport, locale, fonts and seeded content. Assert text direction, wrapping, focus order, enabled state and visible controls before relying on a screenshot. Test desktop and a compact viewport. Test a real target browser when audio permissions, soft keyboards, focus traps or file pickers matter. Stabilize animations and dynamic content for visual comparison.

## Independent review

Give the reviewer the acceptance criterion, edited scope, baseline contract and relevant evidence. Ask for a reproducible discrepancy, affected element and smallest fix. Keep a single writer for the open module. For a multi-model exercise, give the second agent a bounded browser test or candidate review and record what the engineer accepted or rejected. Clearly distinguish generated code, offline verification, Studio validation and observed user behavior.

The optional example `examples/preview.spec.mjs` uses @playwright/test in an existing test project. Supply the published demo URL and its expected build marker via MUSIC_DEMO_URL and MUSIC_DEMO_BUILD. Adapt its test IDs and synthetic seed data to that demo. Run it only when the screen meets this fixture contract.
