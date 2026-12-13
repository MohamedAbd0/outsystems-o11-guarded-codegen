# Writing Python generators

A generator is a Python file that prints one C# lambda, `eSpace => { ... }`, for `applyModelApiCode`. Python owns the inputs, the quoting and the tests; the lambda owns the lookups, guards and edits. The generator never calls the MCP, saves, merges or publishes. Its output is reviewed text.

Write a generator when the edit repeats, carries many literal values (labels, CSS, scripts, JSON-shaped data), must be re-applied after a reset, or needs offline tests. For a one-off change to two properties, write the lambda by hand.

## File shape

```python
"""Targeted patch: show an Explicit badge on MusicCatalogue track rows."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent / "tools"))  # adjust to where lambda_kit lives
from lambda_kit import combine, cs, os_literal, replace_once

LABELS = {"explicit": ("Explicit", "صريح")}  # keep text in a table or data file, not inline
OLD_RULE = ".track-badge{display:none}"


def label(key):
    """An OutSystems expression (code) that picks the label by language."""
    en, ar = LABELS[key]
    return f"If(IsEnglish, {os_literal(en)}, {os_literal(ar)})"


def badge_stage():
    return f"""eSpace => {{
    var picker = eSpace.MobileFlows.Single(f => f.Name == {cs("Instruments")})
        .Nodes.OfType<OutSystems.Model.UI.Mobile.IMobileBlock>().Single(b => b.Name == {cs("TrackPicker")});
    var badge = picker.GetAllDescendantsOfType<ServiceStudio.Plugin.NRWidgets.IExpression>()
        .Single(w => w.Name == {cs("ExplicitBadge")});
    if (!string.IsNullOrEmpty(badge.Value?.Text)) throw new Exception("Already patched or edited by hand");
    badge.SetValue({cs(label("explicit"))});
}}"""


def css_stage():
    return ("eSpace => {\n    var theme = eSpace.MobileThemes.Single(t => t.Name == " + cs("MusicCatalogue") + ");\n"
            + replace_once("theme.StyleSheet", OLD_RULE, "", "hidden track badge") + "\n}")


def patch():
    return combine(badge_stage(), css_stage())


if __name__ == "__main__":
    sys.stdout.write(patch())  # not print: the code must end with "}" and nothing after it
```

One generator per feature, one `patch()` that returns the full lambda, written with `sys.stdout.write` in `__main__` (a trailing newline after the closing `}` is rejected by the host). Keep the lambda deterministic: no timestamps, random names or dict-order dependence. Two runs on the same inputs must print identical text.

## Two quoting layers

Values cross two languages, and each has its own literal:

| Layer | Helper | `Copper "Live" Moon` becomes |
|---|---|---|
| C# string in the lambda | `cs()` | `"Copper \"Live\" Moon"` |
| OutSystems expression Text (wrap in parentheses inside a larger expression when it has line breaks) | `os_literal()` | `"Copper ""Live"" Moon"`; a line break becomes `" + NewLine() + "` |
| An OutSystems expression passed to `SetValue`/`SetArgumentValue` | `os_text()` = `cs(os_literal(...))` | `"\"Copper \"\"Live\"\" Moon\""` |

A model name compared in a lookup (`x.Name == ...`) needs only `cs()`. An expression such as `Tracks.Current.Key` goes through `cs()` as-is: it is code, not text. A Text value shown to the user is an expression containing a literal, so it needs both layers. Never build C# or expressions with f-string quotes around user data; validate identifiers with a regex (see `wire_button.py`) and quote everything else with the helpers.

## Guards before the first mutation

Resolve every target first, by owner and name, with `.Single(...)`: zero or two matches must fail. Then check the old state, then edit. Tests assert that each guard appears before the first assignment.

- **Expected old value.** Before changing an expression, compare its current text with the value the generator was written against and throw with both values if they differ. A hand edit in Studio then stops the patch instead of being overwritten.
- **Repeat runs.** Decide per generator: either reuse what exists (resolve the event or parameter, create only when missing, check its signature) or refuse with `throw new Exception("Already patched")` when a second run would duplicate work. State which in the docstring.
- **Text inside Scripts and CSS.** Replace only a marker that occurs exactly once, with `replace_once(...)`. Emit just the changed chunk; never rewrite a whole Script or theme to change one rule. Prefer the theme for CSS, and after publishing check the CSS the browser is served: an edit to a non-empty block or screen stylesheet is not reliably published. If the vendor contract documents a diagnostic that always follows a theme stylesheet edit, record it as an expected difference instead of a new error.
- **Ownership.** Edit only elements the generator owns. Preserve keys, names, public signatures and the nodes of hand-maintained actions. Bind to an existing manual action; do not rebuild it.

## Composing stages

A larger feature is several stage functions, each returning a full lambda, joined with `combine()`. Each stage runs in its own scope, so they can reuse local names, and the result applies in one `applyModelApiCode` call. Combine only stages that already applied cleanly on their own: if Studio fails without a message, a combined lambda cannot be bisected. Order stages by dependency: data and structures, then the owning screen or block, then events, UI, lifecycle wiring, cleanup, and finally layout of edited flows. A stage reads what an earlier stage created by name; it does not receive C# objects from Python. The whole lambda is one unit: an exception anywhere, in any stage, saves nothing (`mutatedOmlPath` comes back empty), so a late guard still protects the module.

Keep a targeted patch per change and a full builder only for elements that are wholly generated. After a full builder ships, later changes go in targeted patches so manual work in the same module survives.

## Deleting safely

Deletion lives in its own stage and only removes elements that exist (`SingleOrDefault(...)?.Delete()` pattern). Before deleting an action, throw if it is public or still referenced. There is no find-usages call, so search the module: any call node whose `Action` is it, any widget or lifecycle event whose `Destination` is it, any event handler whose `Handler` is it. Retiring a whole demo or old feature is a separate, explicitly run generator, never part of the default `patch()`.

## Testing the emitted text

Tests import `patch()` and assert on the string. They run offline in milliseconds and catch most regressions before Studio sees the code:

- Determinism: two calls give identical output; the lambda envelope is intact.
- Guards precede the first mutation (compare string indices).
- Forbidden operations are absent: `eSpace.Save(`, `omlMerge`, `omlPublish`, and `.Delete(` outside the cleanup stage.
- Values arrive with the right quoting, and hostile input (`"); throw`, newlines, Unicode line separators, Arabic text) is rejected or escaped.
- The exact expressions the feature depends on are present, so a refactor cannot silently drop them.

## Checking against Studio without changing anything

Two cheap live checks before a real apply, both leaving the module untouched:

- **Compile check.** Apply the lambda with names that do not exist in the open module. A compile error means a wrong member or type; a runtime exception from the first lookup ("Flow not found: …" or `Sequence contains no matching element`) means every line compiled.
- **Dry run.** Append `throw new Exception("DRYRUN")` as the last statement. The edits run in memory, the response still lists TrueChange `validationMessages` for the edited model, and nothing is saved.

Facts confirmed this way on Service Studio 11 in December 2026 (re-check on a new Studio version):

- A block instance has exactly one `EventHandlers` entry per block event, created with a null `Handler` as soon as the event exists. Bind by lookup; there is nothing to create.
- A button fires a block event by setting `OnClick.Destination` to the event. A Trigger node inside an action is the other route.
- `GetAllDescendantsOfType<T>` works on Reactive blocks, screens and widgets, and model objects fetched in one lambda compare correctly with `==`.
- `DataType.Equals` agrees with the type's text for basic types, structures, lists and entity identifiers.
- The sandbox screens code, not string literals: JavaScript, CSS or labels that contain words such as `Console` or `System.` inside a C# string are accepted.
- Unqualified `StringComparison.Ordinal` is accepted; any `System.`-qualified name is not.

Passing tests prove the text, not the model. Apply to a candidate, read back the changed elements, and check diagnostics as described in [Studio lifecycle](studio.md).
