# Theme audit and unification

Contents: 1. What unified means · 2. Order of work · 3. Audit · 4. Change the theme · 5. Read it back · 6. Classic and 3.0 · 7. Traps

## 1. What unified means

These four hold, or each exception has a written reason:

| # | Statement | Checked by |
|---|---|---|
| 1 | Every colour, spacing, radius and font size comes from a variable | `audit_styles.py` |
| 2 | Each variable is defined once per selector, and none is used without being defined | `audit_styles.py`; the second half needs `--base` |
| 3 | New CSS goes in the theme, and there are no inline styles | `audit_styles.py` |
| 4 | The same component has the same class everywhere | You, with house rule 2: the saved report has no widget classes, so say it was not checked |

## 2. Order of work

1. Apply `tools/list_styles.cs` in an edit session and save the whole response as `styles/report.json`, outside any public repository. It throws by design and saves nothing *(checked; a 51 kB message came back whole)*.
2. Audit and report. **Stop here unless the user asked for changes.**
3. Put the decisions to the user: the name and value of each variable, which equal values mean different things (a brand blue and a link blue), and which findings stay as exceptions. Never merge two meanings because the values match. Reuse a variable that already holds the value before adding one: `variables` in the audit names those that can be read at every place of the finding. One defined under another selector, such as `.dark`, or in another theme, is not offered.
4. Change the theme only, with one `replace_each`. Then the usual loop: lint, compile check, dry run, apply, read back.
5. Merge on acceptance, publish on request. Then check the served CSS on Login and two other screens.
6. Move CSS out of blocks and screens last, one owner at a time, because a move changes where a rule applies. Add the rule to the theme, publish and check it, and remove the old one as a separate change.

An inline style is an ordinary targeted patch: a class on the widget and a rule in the theme.

## 3. Audit

```sh
python3 "$SKILL/tools/audit_styles.py" styles/ --base base.css --exceptions exceptions.json
```

Both options can be left out. The audit reads colours, and lengths in px, rem, em and pt in margin, padding, gap, radius, font and font-size. Other units and properties are not checked.

`base.css` is the OutSystems UI style sheet the published app loads: open the app, find it in the browser's Network tab, save it. Without it the audit cannot tell a variable that is defined nowhere, and lists that check under `not_checked`. Exit code 0 means no findings and every check ran, 1 findings, 2 unusable input or a check that did not run. Report `not_checked` with the findings.

When the message was cut, `not_checked` names the missing owners. Read each with `getTheme`, `getScreen` or `getWebBlock` and save the plain CSS, without the C# quoting, as `styles/OWNER.css`, such as `styles/block.Components.TrackCard.css`.

`exceptions.json` holds what the user decided to keep:

```json
[
  {"kind": "literal", "owner": "theme.MusicCatalogue", "selector": ".cover", "property": "padding", "value": "3px", "reason": "matches the printed sleeve"},
  {"kind": "variable", "owner": "theme.MusicCatalogue", "variable": "--progress", "reason": "set by the action ShowProgress"},
  {"kind": "inline", "owner": "screen.MainFlow.Home", "style": "width: 40%", "reason": "depends on row data"},
  {"kind": "placement", "owner": "block.Components.TrackCard", "reason": "another module uses the block"}
]
```

## 4. Change the theme

```python
SWAPS = [
    ("color: #1a79cb", "color: var(--link)", 4),
    (".btn-play{background: #1a79cb", ".btn-play{background: var(--brand)", 1),
]
VARIABLES = ".theme-start{}\n:root{--link: #1a79cb; --brand: #1a79cb}"
edit = replace_each("theme.StyleSheet", SWAPS, "blue variables", append=VARIABLES)
```

- Each old text is whole declarations, copied from `spelling` in the audit. The count is how many places in that owner have that spelling. Another count on Studio throws before anything is written.
- Comments in the sheet are left alone, and no old text may hold one.
- When equal declarations mean different things, start each one at its selector, exactly as the sheet writes it.
- A variable defined twice: the last definition applies. Swap the earlier one away, from its selector, such as `(":root{--ink: #111; --gap: 8px", ":root{--gap: 8px", 1)`.
- Giving a value to a variable that had none changes what the user sees, so it is a change of its own.
- The lambda can count differently from the audit: a declaration with a comment inside it is not counted, and a place you kept as an exception is. It then refuses. Start the old text at the selector, or change that place by itself.
- Only the CSS after the Theme Editor's part is changed. A value in that part is changed by the user, in the Theme Editor. `whole_sheet=True` is for a theme without that part, a block or a screen.
- Keep the value the same when you introduce a variable. A new value is a separate change the user can see.

Dry run on a real theme *(checked: 20 equal declarations in one write; the only new diagnostic was `InvalidIconLibrary`, which any theme write reports)*. A merge of a `replace_each` was not run.

## 5. Read it back

A theme does not read back inside the lambda that wrote it. After the apply, run `list_styles.cs` again, save it as `after/report.json`, and compare the text after the generated part:

```python
def own(folder):
    css = next(s["css"] for s in read_styles(folder)[0] if s["owner"] == "theme.MusicCatalogue")
    return css, css[theme_editor_end(css):]

before, _ = own("styles")
expected = replaced(before, SWAPS, append=VARIABLES)
assert own("after")[1].strip() == expected[theme_editor_end(expected):].strip()
```

## 6. Classic and 3.0

The audit prints the generation it reads from `base.css`. Classic defines `--font-size-base`; OutSystems UI 3 defines `--color-text` (read in both style sheets, December 2026). Use the variables the installed generation defines before adding your own. In 3.x write `var(--token-x, 8px)` with a literal, because `--token-*` is not declared at `:root`.

To move an app to 3.0, use OutSystems' own `osui-theme-migration` skill, in `.claude/skills/` of https://github.com/OutSystems/outsystems-ui.

## 7. Traps

- Part of a theme's sheet is generated from the Theme Editor. One real theme held seven equal copies of it *(checked)*, so the tools take the last one as its end. Report the copies; do not remove them with a lambda.
- The first two characters added right after that part can be dropped (from the vendor reference). When nothing follows it yet, start the added text with an empty rule such as `.theme-start{}`.
- Theme CSS also loads on Login. Scope each new rule with a class.
- An edit to a block or screen sheet that already has content can merge and still not be published (from the vendor reference). The proof is the served CSS. When it is stale, the user makes that edit in Studio by hand.
- Before a merge, closing the session discards everything. After one, going back needs a reverse patch or an earlier version of the module.
