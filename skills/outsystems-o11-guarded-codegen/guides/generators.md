# Writing generators

A generator never calls the MCP, saves, merges or publishes: its output is text that gets read and checked first.

Write a generator when the edit repeats, carries many literal values (labels, CSS, data) or must be applied again after a reset. For a one-off change to a property or two, write the lambda by hand: it still goes through `lint`, the compile check and the dry run.

## File shape

```python
"""Targeted patch: give the MusicCatalogue track row its labels, in English and Arabic.

Repeat runs refuse: a label that already has a value stops the patch.
"""
import sys
from lambda_kit import choose, combine, cs, find, lint, replace_once, require_resolved, require_unset  # lambda_kit.py sits next to this file

UI = "ServiceStudio.Plugin.NRWidgets."
BLOCK = "OutSystems.Model.UI.Mobile.IMobileBlock"
LABELS = {  # widget name -> (English, Arabic). Text lives in data, never inside the C#.
    "ExplicitBadge": ("Explicit", "صريح"),
    "PreviewLabel": ("Preview", "استماع"),
}
OLD_RULE = ".track-badge{display:none}"


def labels_stage():
    guards, edits = [], []
    for index, (widget, (english, arabic)) in enumerate(sorted(LABELS.items())):
        var = f"label{index}"
        guards += [find(var, f"picker.GetAllDescendantsOfType<{UI}IExpression>()", widget, "expression"),
                   require_unset(f"{var}.Value", widget)]
        edits += [f"{var}.SetValue({cs(choose('UseEnglish', english, arabic))});",
                  require_resolved(f"{var}.Value", widget)]
    return "eSpace => {\n" + "\n".join([
        find("flow", "eSpace.MobileFlows", "Instruments", "UI flow"),
        find("picker", f"flow.Nodes.OfType<{BLOCK}>()", "TrackPicker", "block"),
        *guards,  # every lookup and guard first
        *edits,   # then the edits
    ]) + "\n}"


def css_stage():
    return "eSpace => {\n" + "\n".join([
        find("theme", "eSpace.MobileThemes", "MusicCatalogue", "theme"),
        replace_once("theme.StyleSheet", OLD_RULE, "", "hidden track badge"),
    ]) + "\n}"


def patch():
    return combine(labels_stage(), css_stage())


if __name__ == "__main__":
    code = patch()
    problems = lint(code)
    if problems:
        sys.exit("\n".join(problems))  # a lambda that breaks the house rules never leaves the generator
    sys.stdout.buffer.write(code.encode("utf-8"))
```

- One generator per feature. Stage functions each return a full lambda; `patch()` returns the one lambda to apply.
- Write bytes, not `print`: the code must end with `}` and nothing after it, and Arabic must survive whatever encoding the console has.
- Keep it deterministic: no timestamps, random names or reliance on set order. Two runs on the same inputs print identical text.
- `UseEnglish` above stands for whatever your module uses to know the language. Inside a block or screen, an expression names its inputs and local variables plainly: `Title`, `UseEnglish`.
- Mark a deliberate shortcut with a `# ponytail:` comment that names its limit and when to lift it, for example `# ponytail: one card size; add a Size input when a second size is designed`.
- Copy `tools/lambda_kit.py` next to the generator, as the import above assumes. It is one file with no dependencies.
- A stage never returns early: `return;` skips the host's save and every later stage. Throw, or put the edits inside an `if`.

## Helpers in `lambda_kit`

| Helper | Emits |
|---|---|
| `cs(value)` | C# string literal |
| `os_literal(value)` | OutSystems Text literal: quotes doubled, line breaks as `NewLine()` |
| `os_text(value)` | `cs(os_literal(value))`, for `SetValue`, `SetStyle`, `SetArgumentValue` |
| `choose(flag, a, b)` | OutSystems `If(flag, "a", "b")`; wrap in `cs()` for `SetValue` |
| `find(var, source, name, what)` | Declares `var` as the one element of `source` with that name; zero or several throw `Expected exactly one <what> named <name>, found N`. It also declares `<var>Found`, so keep `var` unique within a stage |
| `require_unset(expr, what)` | Throws when an expression already has a value |
| `require_resolved(expr, what)` | Throws when an expression you just set did not parse or resolve |
| `require_name(var, name)` | Throws when a new element did not get the name you asked for, because that name was taken |
| `replace_once(target, old, new, what)` | Swaps, or removes with `new=""`, one whole CSS rule or declaration that occurs exactly once in a style sheet |
| `replace_each(target, swaps, what)` | Swaps repeated CSS declarations, each with its exact count, and can add text in the same write ([Theme](theme.md)) |
| `replaced(sheet, swaps)` | The same swap in Python: the expected text for a read-back |
| `append_once(target, text, what)` | Adds CSS to the end of a style sheet; throws when it is already there. One call per theme per lambda |
| `remove_client_action(name)` | Deletes a client action only if it is unused, not public and not a function |
| `layout(action)` | Arranges the action's nodes as a tree |
| `combine(*lambdas)` | One lambda from several stages, each in its own scope |
| `lint(code)` | House rules, host contract, what contract 6 rejects, a new name nobody checked, an inline style and `GetUserId()` as an argument; `[]` means clean. Three exceptions: `allow_custom_code=True` within the limits of house rule 1, and, when the user grants them, `allow_inline_style=True` and `keep_layout=("actionVariable",)`. On the command line: `--allow-custom-code`, `--allow-inline-style`, `--keep-layout actionVariable`. It reads the text and does not compile it: an empty list means none of these shapes was found |
| `compile_check(code)`, `dry_run(code)` | The two no-save variants (see [Studio lifecycle](studio.md)) |

## Two quoting layers

Values cross two languages, each with its own literal.

| Layer | Helper | `Copper "Live" Moon` becomes |
|---|---|---|
| C# string in the lambda | `cs()` | `"Copper \"Live\" Moon"` |
| OutSystems Text value | `os_literal()` | `"Copper ""Live"" Moon"` |
| Text value handed to `SetValue` and friends | `os_text()` | `"\"Copper \"\"Live\"\" Moon\""` |

- A model name in a lookup (`x.Name == ...`) needs only `cs()`.
- An expression such as `GetTracks.List.Current.Track.Id` is code: pass it through `cs()` as it is.
- Text shown to the user is an expression that contains a literal, so it needs both layers: `os_text()`. So do style classes.
- Never put quotes around data with an f-string. Quote with the helpers, and check identifiers with a regular expression as `wire_button.py` does.
- If the generator substitutes a placeholder of its own into expression text, pick one that cannot occur in an expression, such as `@@ROW@@`. The vendor reference records a `$` placeholder landing inside a format string.

## Guards before the first edit

Resolve every target, check the old state, then edit. A guard that throws after an edit still saves nothing (the lambda is one unit), but putting guards first keeps the failure message about the real cause. Tests assert the order.

- **Lookups.** Use `find()`: by owner and name, exactly one match. `Single()` works too but its message does not say which name was wrong.
- **Old value.** Before changing something, compare it with the value the generator was written against (`require_unset`, or, to change one value into another, a check such as `if (title.Value.Text != <the old text>) throw ...` that shows what it found). A hand edit made in Studio then stops the patch instead of being overwritten.
- **Repeat runs.** Decide per generator and say so in the docstring: reuse what exists (resolve, create only when missing, check its signature), or refuse (`throw new Exception("TrackCard already exists")`). Creating a name that exists does not fail on its own: the API returns `TrackCard2` *(checked)*. The read tools print an element as creation code (`CreateClientAction("X")`); running that text against a module that has `X` makes a second one, so look the element up and change it in place. Two checks stop a silent copy, and `lint` asks for one of them on every name: throw first when the element exists (`if (flow.Nodes.Any(known => known.Name == "TrackCard")) throw ...`), or put `require_name(var, name)` right after the create. What goes inside a block, screen or action the same stage just created needs neither, as long as you use each name once there. A new container on an existing screen does: widget names are shared across the screen. `lint` does not check nodes: a stage that adds nodes to an action that was already there needs its own guard, such as throwing when a node of that name exists.
- **Expressions.** An unset expression is `null`; a set one has `.Text` *(checked)*. Setting a broken one does not throw: it is stored with `.Type == null` and only the validator reports it *(checked)*. Follow each `SetValue` with `require_resolved`.
- **CSS.** Change or remove an existing rule with `replace_once`. The old text must be the whole rule, from its full selector, or whole declarations, and occur exactly once: `.track-badge{display:none}` is refused where the sheet says `.parent .track-badge{display:none}`, because taking it out would leave `.parent` to join the next rule. Text inside a CSS comment does not count and is not changed. The old and the new text must open and close the same braces and both end with `;` or neither, so a swap cannot join two declarations; the helper refuses otherwise. Add new rules with one `append_once`. Declarations that repeat, or a change that must both replace and add on one theme, take one `replace_each` ([Theme](theme.md)). Write a theme's style sheet once per lambda: inside the lambda that changed it, a theme keeps returning its old text while the validator already sees the new one *(checked)*, so a second `append_once` or `replace_once` on it would be built from text without the first. Join the rules in Python. `lint` reports any style sheet written twice in one lambda (it cannot tell a theme from a block, whose text does read back *(checked)*). `append_once` compiled and ran on a theme in a dry run; its refusal on a second run, after a merge, was not run. Two more theme traps come from the vendor reference and were not run here: the first two characters written right after the Theme Editor's own `:root { }` block can be dropped, so begin appended CSS with a throwaway empty rule and no comment banner; and theme CSS loads on every screen, the login screen included, so scope each rule with a class. Put app-wide rules in the theme: the vendor reference records that edits to a block or screen style sheet that already has content are not reliably published.
- **Ownership.** Edit only what the generator owns. Keep keys, names, public inputs and the nodes of actions someone wrote by hand.

## Stages

A larger feature is several stage functions joined with `combine()`. Each stage runs in its own C# scope, so stages can reuse local names, and a later stage finds what an earlier one created by name. The result applies in one call, and an exception in any stage saves nothing.

Order stages by dependency: data and structures, the block or screen, its events, the widgets, the wiring on parents, then deletions. Lay an action out in the stage that creates its nodes.

Dry-run the stages as a growing prefix: stage 1, then `combine(stage1, stage2)`, and so on. A dry run saves nothing, so a stage that needs what an earlier one creates cannot run alone; and when the runner fails without a message, the stage added last is the one to look at.

Keep a full builder only for elements that are wholly generated (`examples/build_track_card.py`). Once it has shipped, later changes go in targeted patches, like the one above, so manual work in the module survives.

## Deleting

- `remove_client_action(name)` refuses when the action is missing, public, a function, or still called anywhere in the module. The search covers call nodes inside screen and block actions *(checked)*. Call nodes are the only references to look for: the API refuses a module client action as a Button or Link click, a block's On Ready and a block event handler *(checked)*. A function is refused because expressions can call it and no search sees that.
- For any other kind of element `lambda_kit` has no helper. Look for every reference yourself (call nodes by `Action`, widget events by `Destination`, event handlers by `Handler`) and throw if one remains. `element.Referrers` is a shorter guard for the same thing: a client action called by one node, and a block event raised by one button, each reported one referrer and none before *(checked)*, so `if (old.Referrers.Any()) throw new Exception(...)` stops a delete that would leave one of those broken. A reference from inside an expression was not tried, so a function, or anything an expression can name, still needs a check by hand. When the server lists `getReferrers`, call it with the element's name and type before the edit session opens: it reads the live module and lists what uses the element in this module (from the vendor reference, not run here: the server used for the checks does not have it). An empty answer does not cover other modules that use a public element, and a server without the tool has not told you the element is unused.
- Clearing the default child of a button you just created is construction, not deletion.
- Delete only what the user asked to delete, in a stage of its own at the end. Never add a deletion to a patch on your own initiative; retiring a whole feature is a separate generator the user runs on purpose.

## Testing the emitted text

Tests import `patch()` and assert on the string. They run offline in milliseconds. `checks/test_engineering.py` shows the pattern on the worked example.

- `lint(patch()) == []`.
- Two calls give identical output.
- Each guard appears before the first edit of its stage (compare string positions in the stage's own text).
- Every target has its old-value guard (one `require_unset` per widget), so a value someone filled in by hand stops the patch.
- A component is created once (`count('CreateBlock("TrackCard")') == 1`) and placed as many times as the data says.
- Hostile values (quotes, line breaks, Arabic, `"); throw`) arrive quoted.
- The exact expressions the feature depends on are present, so a refactor cannot drop them unnoticed.

## What the sandbox accepts

Write for MCP contract 6, whose check accepts a smaller C# than the older ones (from the vendor reference). What passes it also runs on every older contract, so there is one way to write, whatever server the user has.

| Contract 6 rejects | Write instead |
|---|---|
| `for`, `while`, `do` | `foreach` with `break` and `continue`. For a walk of unknown length, go over a list as long as the worst case and `break` when done, as `layout()` does |
| Local functions, `Action<>` and `Func<>` variables, recursion through them | Repeat the few lines, or keep a `List` as a stack and loop over it. A lambda may only be an argument: `.Where(one => ...)` |
| `try`, `using`, `lock`, `goto`, `dynamic` | A guard that throws with a clear message |
| `new { A = 1 }`, `new int[3]` | A tuple `(A: 1, B: 2)`, `new[] { 1, 2 }`, `new List<int>()` |
| Static calls: `string.Format`, `string.IsNullOrWhiteSpace`, `int.Parse`, `Enumerable.Range`, `Guid.NewGuid`, `nameof(...)` | `$"..."` or `+`, `(text ?? "").Trim() == ""`, values computed in Python. `string.Join`, `string.IsNullOrEmpty`, `Math.Min`, `Math.Max` and `ExpressionDefinition.Parse` are accepted |

`lint` looks for these by shape, so the compile check on Studio has the last word.

- LINQ, `Dictionary`, `HashSet`, `List`, tuples, `switch`, `is` patterns, `out var` and `StringComparison.Ordinal` work with `imports: []`.
- `Console`, reflection and any `System.`-qualified name are rejected. The check reads code, not strings: text that contains those words is fine.
- Only `OutSystems.Model.*` namespaces may be imported. Write OutSystems and ServiceStudio types in full, and .NET types with no namespace (`Dictionary`, `StringComparison`, `Exception`), since a `System.` prefix is rejected.
- `DataType.Equals` compares types correctly for basic types, structures, lists and identifiers.
- C# 12 collection expressions (`[a, b]`) are rejected before compiling: write `new[] { a, b }`.

These take the runner down without an error message (from the vendor reference): a walk over `.Widgets` level by level (use `GetAllDescendantsOfType<T>()`), a bare `IExpression` (write `ServiceStudio.Plugin.NRWidgets.IExpression`), `screen.ClientActions` (a screen's actions are `screen.ScreenActions`), `IMobileListWidget` (the List widget is `ServiceStudio.Plugin.NRWidgets.IList`) and the margin setters of a block instance (set the spacing with a class in the theme: `CustomStyle` is an inline style, which `lint` reports). A probe that crashes returns nothing either, so try one unproven member per probe.

Passing tests prove the text, not the model. Continue with [Studio lifecycle](studio.md).
