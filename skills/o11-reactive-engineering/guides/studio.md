# Studio lifecycle

The calls, in order, for taking a generated lambda from text to a published module. Tool names are those of the Service Studio MCP for O11; check the tool list of your server, because the set differs between versions.

Sections 1 to 4 were run while this skill was written. Sections 5 to 7 follow the tool contract and the vendor reference: a real apply, merge and publish was not run again for it.

Every tool except `listApps` takes its arguments inside `input`, next to `sessionToken`, and names the module with `eSpaceName`:

```json
{ "sessionToken": "<token>", "input": { "eSpaceName": "MusicCatalogue", "imports": [], "code": "eSpace => { ... }" } }
```

## 1. Connect and look

1. `createSessionToken`, once per session. The user approves it in Studio. Reuse the token on every call.
2. `listApps` to confirm the module is open and get its exact name.
3. Read what you will touch: `getScreen`, `getWebBlock`, `getClientAction` (pass `includeJson: "Never"`).
4. Baseline: call `getValidationMessages` with no filter and save the JSON as `before/messages.json`. Save the read output of each element the lambda looks up or sits next to but must not alter (the parent screen, a handler action, a sibling block) as `before/<Name>.txt`. `before/` and `after/` are folders you create in your own working directory; you write each response into them yourself.
5. If the user has unsaved manual work in the module, agree how it enters the baseline before going on.

## 2. Open an edit session

If the server lists `startOmlEditSession`, call it once before the first `applyModelApiCode`: every apply needs an open session, including the ones that only throw. It refuses when a session is already open; in that case find out whose it is before continuing.

When the change builds UI, apply `tools/list_blocks.cs` now to see which blocks can be reused. It throws its report and saves nothing. Skip it for a change that only wires or relabels what exists.

`endOmlEditSession` is the only call that closes the session, and it discards everything that was not merged; merging does not close it. Call it when the work on the module is finished or abandoned. A session opened only for a block listing, compile checks or dry runs must be closed too.

## 3. Compile check

```sh
python3 "$SKILL/tools/lambda_kit.py" compile-check patch.cs > patch.compile.cs
```

`$SKILL` is the skill's folder; run from your project folder. Apply `patch.compile.cs`: its text is the `code` you send. The lambda's own statements sit behind a condition that is never true, so they compile and do not run. The wrapped files are working files for you, not something to hand to the user.

| Response | Meaning |
|---|---|
| `exceptionMessage: "COMPILED"` | Every member and type exists. Go on |
| An MCP tool error instead of a result | Compile error or sandbox rejection. The message names the line; fix the generator |

## 4. Dry run

```sh
python3 "$SKILL/tools/lambda_kit.py" dry-run patch.cs > patch.dryrun.cs
```

Apply `patch.dryrun.cs`. The edits run in memory, then the final throw discards them.

| Response | Meaning |
|---|---|
| `exceptionMessage: "DRYRUN"`, `mutatedOmlPath: ""` | The lambda ran to the end. Nothing was saved |
| Another `exceptionMessage` | A guard or a lookup stopped it. The message says which. Nothing was saved |
| Empty `exceptionMessage` and empty `mutatedOmlPath` | The runner crashed. See "When it fails" |

The response carries `validationMessages` for the model as edited. Save the whole response as `after/messages.json` and run:

```sh
python3 "$SKILL/tools/verify_candidate.py" before/ after/
```

The tool sees that the response is a dry run: it compares the diagnostics and does not ask for the protected elements, because nothing was saved for a read tool to show. A response that stopped on a guard or crashed is refused with exit code 2, since its diagnostics describe a model the lambda never finished editing.

A new error means the change is not ready. Read every new warning: some are the honest state of a half-built feature (an action nothing calls yet), others are mistakes.

## 5. Apply

Apply `patch.cs` itself. A clean run returns a non-empty `mutatedOmlPath`: keep it, the merge needs it. Then:

- Read the changed elements back with the read tools. They follow the candidate, not the live module.
- Call `getValidationMessages` again, save it over `after/messages.json`, read the protected elements into `after/` under the same file names, and run `verify_candidate.py` again.
- If a second lambda is needed, apply it now: edits chain on the candidate. Keep the newest `mutatedOmlPath`.

A clean run can still be wrong: a lambda that touches nothing saves an unchanged candidate, and a candidate can be saved with errors in it. That is why the read back and the comparison are not optional.

## 6. Merge, then publish if asked

- `omlMerge` with `eSpaceName` and the newest `mutatedOmlPath`, once, when the user accepts the change. Never merge the same file twice.
- `merged: false` gives no reason in the response: Studio shows it in a dialog. Ask the user what it says. Do not retry the same file; reset, fix the cause, apply again.
- After the merge, a flow that is open in Studio keeps its old drawing until the user leaves it and comes back. Say so.
- `omlPublish` only when the user asks to publish. It publishes the live module, so merge first, and it needs a permission the user grants in Studio; `status: "blocked"` is a result to report, not to work around.
- `omlReset` drops an unmerged candidate.
- `omlRefreshReferences` also drops the candidate from view. Refresh before starting, or after merging.

## 7. After publishing

Confirm the browser is on the new build before testing behaviour: assert on something this change added or changed, such as a new label or the changed CSS as served. Do not add a marker element to the module for this. See [Evidence and review](evidence.md).

## When it fails

| What you see | Cause | Do |
|---|---|---|
| Tool error mentioning a type or member | Compile error | Check the member in the `servicestudio-mcp-oml` docs |
| Tool error mentioning `Console`, `System` or an import | Sandbox | Remove it. .NET types need no namespace; OutSystems types are written in full |
| Your own guard message | Wrong input or the module is not in the expected state | Fix the input, or stop and tell the user |
| `Expected exactly one … found 0` | The name or owner is wrong | Read the element again; do not guess a second name |
| Empty message, nothing saved | The runner crashed | Apply stages one at a time, then halve the failing stage. Usual causes are listed at the end of [Writing generators](generators.md) |
| Clean, saved, but nothing changed | The lambda did not reach the model | Read back; check the lookups |
| Saved with a new error | Invalid candidate | Do not merge. Fix forward with another lambda, or `omlReset` |
| A new `InvalidIconLibrary` error after editing the theme style sheet | The validator reports it after any write to the theme's style sheet *(checked)*; it is not about your CSS | Leave the icon library alone; the vendor reference records that such edits still merge and publish. `verify_candidate.py` lists it as a new error: name it in the report as the validator's |

A message of 9,000 characters came back whole *(checked)*, so a guard can say exactly what it found.

## Other setups

- Studio on another machine: the `outsystems-remote-apply-and-test` skill covers the connection. Confirm access to Studio and access to the published app separately.
- Designs in Figma: read the frame as the source for section 1 of [Native components](native.md). Generated web code from a design tool is a picture of the design, not something to paste into the module.
- Keep addresses, credentials and environment names in the project, never in a generator or in this skill.

Public references: [O11 MCP setup](https://success.outsystems.com/documentation/11/outsystems_mcp/get_started_with_outsystems_mcp/) · [O11 MCP contract](https://github.com/OutSystems/outsystems11-mcp).
