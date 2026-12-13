# Evidence and review

## Before and after

`tools/verify_candidate.py BEFORE AFTER` compares two folders of raw MCP output. There is nothing to convert.

| File | Put in it |
|---|---|
| `messages.json` | The JSON from `getValidationMessages`, or the whole response of `applyModelApiCode` (a dry run included) |
| Any other file | The text a read tool returned for an element the change must not touch, under the same file name in both folders |

`examples/before` and `examples/after` are a small pair that passes.

What it reports:

- **errors** (exit code 1): a new diagnostic of type Error, or a protected element whose text differs or is missing.
- **warnings**: new diagnostics of type Warning. Decide each one: fix it, or accept it and say why.
- **resolved**: diagnostics that are gone.

Diagnostics are matched by element (`ownerKey`, else `ownerPath`), rule (`id`) and `detail`, never by count, so an old error replaced by a new one is caught.

Limits to keep in mind:

- Protected elements are compared as text. Read them with the same tool and the same arguments on both sides. When one is reported as changed, look at the named line before concluding: the element may really have changed, or the tool may have ordered something differently.
- List only elements that must stay as they are. What the change is meant to modify belongs in the read back, not in the protected set.
- Baseline errors stay visible in both folders. They are not yours, but they can still block a publish: report them.
- A pass says the diagnostics and the protected elements are unchanged. It says nothing about behaviour.

## The published build

Keep the four kinds of evidence apart in the report: offline tests, Studio validation, the saved candidate, and what a user sees. A test that ran against a local HTML fixture is not a test of the published app.

First prove which build the browser has: a build marker on the page, or the changed CSS as served. Then test behaviour:

- **Rows.** Seed two entries that can be told apart. Act on the second and assert that the second one responded. A handler that always takes the first row passes a one-row test.
- **Stale responses.** Delay the request for A, move to B, let B finish, then release A. B and its controls must stay current.
- **Two languages.** Same build, viewport and seeded content for both. Assert text direction, wrapping, focus order and enabled state before relying on a screenshot. Test a desktop and a narrow viewport.
- **Real devices.** Use a real target browser when audio permission, the soft keyboard, focus traps or file pickers matter.

`examples/preview.spec.mjs` is a Playwright test for the music example. It reads the app URL and the expected build marker from `MUSIC_DEMO_URL` and `MUSIC_DEMO_BUILD`; adapt its test IDs and seed data to the app under test.

## Independent review

Give the reviewer the acceptance criterion, what was edited, the baseline and the evidence. Ask for a reproducible discrepancy, the element it affects and the smallest fix. Keep one writer on the open module: a second agent gets a bounded browser test or a candidate to review, not the edit session.

## Lean review

House rule 5 is checked by reading, not by `lint()`. When the user asks what can be cut from a generator or a change ("is this over-built?", "what can we delete?"), and before you hand over a generator you wrote, list what should go. One line per finding: where, a tag, what to cut, what replaces it.

| Tag | Finding | Example |
|---|---|---|
| `delete:` | Built but not asked for, or used by nothing | `build_cards.py:41 delete: event SkipRequested, nothing raises it. Nothing replaces it.` |
| `reuse:` | Rebuilds what the module or a reference already has | `build_cards.py:58 reuse: second copy of the card's widget tree. One TrackCard block, two instances.` |
| `native:` | An action or custom code doing what a widget or property does | `build_cards.py:73 native: action that hides the badge. An If widget on IsExplicit.` |
| `yagni:` | Flexibility with a single use ("you aren't going to need it"): a block placed once with no state or event, an input that always gets the same value, an action that only forwards | `build_cards.py:20 yagni: input Size, always "Wide". A fixed class until a second size is designed.` |
| `shrink:` | The same result from less lambda | `build_cards.py:30-36 shrink: the flow is looked up three times. One find(), reused.` |

End with `net: N elements and M lines can go`, or `Lean already.` when there is nothing. The review lists; it changes nothing until the user says which findings to apply.

Guards, `require_resolved`, tests, the compile check and the dry run are never findings. Wrong behaviour is not a lean finding either: it goes to the independent review above.

To see what was simplified on purpose, list the markers: `grep -rn "# ponytail:" .`

## Report

End with a short report the user can act on:

- what changed, by element name;
- what was left out on purpose, and when to add it;
- the highest check reached (see the table in `SKILL.md`) and its result;
- new warnings and what was decided about each;
- what was not checked, and why.
