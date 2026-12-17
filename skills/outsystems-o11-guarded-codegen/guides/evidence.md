# Evidence and review

## Before and after

`tools/verify_candidate.py BEFORE AFTER [--expect RULE_ID]` compares two folders of raw MCP output. There is nothing to convert.

| File | Put in it |
|---|---|
| `messages.json` | The JSON from `getValidationMessages`, or the whole response of `applyModelApiCode` (a dry run included) |
| Any other file | The text a read tool returned for an element the change must not touch, under the same file name in both folders |

`examples/before` and `examples/after` are a small pair that passes.

What it reports:

- **errors** (exit code 1): a new diagnostic of type Error, or a protected element whose text differs or is missing. After a dry run a missing one is not an error: nothing was saved, so there is nothing to read.
- **warnings**: new diagnostics of type Warning. Decide each one: fix it, or accept it and say why. An edit can surface a warning on an element it did not touch: adding a screen to a flow brought up a role warning on two other screens of that flow that the baseline call had not listed *(checked)*. Say so in the report instead of fixing what is not yours.
- **resolved**: diagnostics that are gone.

`--expect InvalidIconLibrary` belongs on every change that writes a theme's style sheet: the validator reports that error after any such write ([Studio lifecycle](studio.md)). New errors of an expected rule are listed under warnings as `expected error` and do not fail; every other new error still does. Use it only for a rule known to come with this kind of change, and name it in the report.

Diagnostics are matched by element (`ownerKey`, else `ownerPath`), rule (`id`) and `detail`, never by count, so an old error replaced by a new one is caught.

Exit code 2 means the input cannot be compared. That includes an `applyModelApiCode` response, on either side, that stopped before its end (a guard, `COMPILED`, a crash) or that says both `DRYRUN` and a saved file: it is not a result to compare.

Limits to keep in mind:

- Protected elements are compared as text. Read them with the same tool and the same arguments on both sides. When one is reported as changed, look at the named line before concluding: the element may really have changed, or the tool may have ordered something differently.
- List only elements that must stay as they are. What the change is meant to modify belongs in the read back, not in the protected set.
- Baseline errors stay visible in both folders. They are not yours, but they can still block a publish: report them.
- A pass says the diagnostics and the protected elements are unchanged. It says nothing about behaviour.

## The published build

Keep the kinds of evidence apart in the report, one per rung of the table in `SKILL.md`: offline tests, the compile check, the dry run, the saved candidate, and what a user sees. A test that ran against a local HTML fixture is not a test of the published app.

First prove which build the browser has: assert on something this change added or changed, such as a new label or the changed CSS as served. Do not add a marker element to the module for this. Then run the checks the change calls for:

- **Rows**, when the change touches a list. Use two entries that can be told apart. Act on the second and assert that the second one responded. A handler that always takes the first row passes a one-row test.
- **Stale responses**, when the change starts a request the user can outrun. Delay the request for A, move to B, let B finish, then release A. B and its controls must stay current.
- **Two languages**, when the screen has both. Same build, viewport and content for each. Assert text direction, wrapping, focus order and enabled state before relying on a screenshot. Test a desktop and a narrow viewport.
- **Real devices**, when audio permission, the soft keyboard, focus traps or file pickers matter. Use a real target browser. On a Mobile app a browser run leaves more out: [Mobile modules](mobile.md), section 4.

`examples/preview.spec.mjs` is a Playwright test for the music example. It reads the app URL from `MUSIC_DEMO_URL`. Its test IDs assume the widgets carry a `data-testid` attribute; where they do not, locate by role and text. Adapt the locators and the two entries to the app under test.

## Independent review

Give the reviewer the acceptance criterion, what was edited, the baseline and the evidence. Ask for a reproducible discrepancy, the element it affects and the smallest fix. Keep one writer on the open module: a second agent gets a bounded browser test or a candidate to review, not the edit session.

## Lean review

House rule 5 is checked by reading, not by `lint()`, at two moments:

- On a generator you are writing, after the offline tests and before the Studio checks (step 3 of the loop). Apply what you find, and name it in the report.
- On someone else's generator, or a change that is already applied, when the user asks what can be cut ("is this over-built?", "what can we delete?"). List the findings and change nothing until the user says which to apply.

One line per finding: where, a tag, what to cut, what replaces it.

| Tag | Finding | Example |
|---|---|---|
| `delete:` | Built but not asked for, or used by nothing | `build_cards.py:41 delete: event SkipRequested, nothing raises it. Nothing replaces it.` |
| `reuse:` | Rebuilds what the module or a reference already has | `build_cards.py:58 reuse: second copy of the card's widget tree. One TrackCard block, two instances.` |
| `native:` | An action or custom code doing what a widget or property does | `build_cards.py:73 native: action that hides the badge. An If widget on IsExplicit.` |
| `yagni:` | Flexibility with a single use ("you aren't going to need it"): a block placed once with no state or event, an input that always gets the same value, an action that only forwards | `build_cards.py:20 yagni: input Size, always "Wide". A fixed class until a second size is designed.` |
| `shrink:` | The same result from less lambda | `build_cards.py:30-36 shrink: one stage looks the flow up three times. One find() per stage.` |

End with `net: N elements and M lines can go`, or `Lean already.` when there is nothing.

Nothing that rule 5 says stays is a finding: guards, `require_resolved`, names and Labels, `layout()`, tests, the compile check and the dry run. Wrong behaviour is not a lean finding either: it goes to the independent review above.

To see what was simplified on purpose, list the markers: `grep -rn "# ponytail:" .`

## Report

End with a short report the user can act on:

- what changed, by element name;
- what was left out on purpose, and when to add it;
- the highest check reached (see the table in `SKILL.md`) and its result;
- new warnings and what was decided about each;
- what was not checked, and why.
