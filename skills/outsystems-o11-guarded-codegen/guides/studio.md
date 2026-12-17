# Studio lifecycle

The calls, in order, for taking a generated lambda from text to a published module. Tool names are those of the Service Studio MCP for O11; check the tool list of your server, because the set differs between versions.

The server changes between Service Studio releases, and the vendor numbers those changes as an MCP contract. The server's instructions open with it (`Service Studio <version>, MCP contract <N>`); a server with no such line is the oldest kind. This skill is written for contract 6, and its lambdas also run on the older ones. Use the tool names your server lists, and where a tool's own description differs from this guide, follow the description. These differences matter here (from the vendor reference, not run here):

- The open modules are listed by `listOpenModules` on current servers and by `listApps` on older ones.
- When the rows carry a `tabId`, pass it as `eSpaceName`. A module name that is open in two tabs is refused with `MODULE_AMBIGUOUS`, and the message lists the tab ids to choose from.
- Contract 6 accepts a smaller C#: see the end of [Writing generators](generators.md). A rejected lambda comes back as a tool error with `restrictionErrors` and the line, such as `(12,5) error: while loops are not allowed.`
- From contract 6 the response carries `exceptionStackTrace` when the code threw.
- From contract 6 Studio spreads out new nodes that overlap before it saves. It only separates them, so `layout()` is still needed for a tree.

The *(checked)* statements in these guides were run on older servers, the newest of them contract 2. That one accepts `while` and stored lambdas, so a lambda that runs there can still be refused by contract 6: `lint` is what tells you.

Sections 1 to 4 were run while this skill was written. Sections 5 to 7 follow the tool contract and the vendor reference: a real apply, merge and publish was not run again for it.

Every tool except the one that lists the open modules takes its arguments inside `input`, next to `sessionToken`, and names the module with `eSpaceName`:

```json
{ "sessionToken": "<token>", "input": { "eSpaceName": "MusicCatalogue", "imports": [], "code": "eSpace => { ... }" } }
```

## 1. Connect and look

1. `createSessionToken`, once per session. Tell the user first: the call waits until they approve a dialog in Studio, which can sit behind other windows. Reuse the token on every call, also after a reconnect.
2. List the open modules (`listOpenModules`, or `listApps`) to confirm the module is open, get the value to pass as `eSpaceName`, and read its `moduleType`. This skill covers Reactive modules. For a Mobile module read [Mobile modules](mobile.md) as well: its *(checked)* statements ran on one new template module, the rest come from documentation. For Traditional Web use the vendor's skill.
3. Read what you will touch: `getScreen`, `getWebBlock`, `getClientAction` (pass `includeJson: "Never"`). Send these reads one at a time: parallel reads right after a module is opened or a session ends can fail with a file-not-found error (from the vendor reference, not run here). Run a failed read again on its own.
4. Baseline: call `getValidationMessages` with no filter and save the JSON as `before/messages.json`. Save the read output of each element the lambda looks up or sits next to but must not alter (the parent screen, a handler action, a sibling block) as `before/<Name>.txt`. `before/` and `after/` are folders you create in your own working directory; you write each response into them yourself.
5. If the user has unsaved manual work in the module, agree how it enters the baseline before going on.

The session and write tools (`startOmlEditSession`, `endOmlEditSession`, `applyModelApiCode`, `omlMerge`, `omlReset`, `omlRefreshReferences`, `omlPublish`) are a Beta feature of the vendor. The first time you use one in a conversation, tell the user so and give them the vendor's notice: https://www.outsystems.com/legal/beta-features-agreement. A session opened only for a compile check or a dry run counts.

## 2. Open an edit session

If the server lists `startOmlEditSession`, call it once before the first `applyModelApiCode`: every apply needs an open session, including the ones that only throw. It refuses when a session is already open. The session belongs to the module in Studio, not to your conversation, so it may be another agent's or an earlier conversation's and may hold edits that were never merged: check with the user before you close it, and never apply into it.

While a session is open, the read tools show its working copy: the module as it was when the session started, plus your applies. They do not show what the user changes in Studio meanwhile, and reading again does not refresh it (from the vendor reference, not run here). That is why the baseline in section 1 is taken before the session opens. If the user edits the module by hand during the work, the session is out of date, but closing it discards whatever you applied and did not merge. Stop, tell the user what would be lost, and let them choose: merge it first, or close the session and apply the same lambda again in a fresh one.

When the change builds UI, apply `tools/list_blocks.cs` now to see which blocks can be reused. It throws its report and saves nothing. Skip it for a change that only wires or relabels what exists.

Merging does not close the session. `endOmlEditSession` closes it and discards everything that was not merged. A reset, or a refresh of references, that discards edits closes it as well (from the vendor reference, not run here), and the next apply then needs a new session. Call it when the work on the module is finished or abandoned. A session opened only for a block listing, compile checks or dry runs must be closed too.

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

Add `--expect InvalidIconLibrary` when the lambda writes a theme's style sheet. The tool sees that the response is a dry run: it compares the diagnostics and does not ask for the protected elements, because nothing was saved for a read tool to show. A response that stopped on a guard or crashed is refused with exit code 2, since its diagnostics describe a model the lambda never finished editing.

A new error means the change is not ready. Read every new warning: some are the honest state of a half-built feature (an action nothing calls yet), others are mistakes.

## 5. Apply

Apply `patch.cs` itself. A clean run returns a non-empty `mutatedOmlPath`: keep it, the merge needs it. Then:

- Read the changed elements back with the read tools. They follow the candidate, not the live module.
- Call `getValidationMessages` again, save it over `after/messages.json`, read the protected elements into `after/` under the same file names, and run `verify_candidate.py` again.
- If a second lambda is needed, apply it now: edits chain on the candidate. Keep the newest `mutatedOmlPath`.

A clean run can still be wrong: a lambda that touches nothing saves an unchanged candidate, and a candidate can be saved with errors in it. That is why the read back and the comparison are not optional.

## 6. Merge, then publish if asked

- `omlMerge` with `eSpaceName` and the newest `mutatedOmlPath`, once, when the user accepts the change. Never merge the same file twice. The vendor's skill merges as its default last step; this skill waits for the user, because a generated change is read before it lands.
- `merged: true` does not mean the user kept everything: in Studio's compare window they can leave changes out. The working copy still holds those, so the next merge offers them again. When the user tells you they declined part of it, close the session and open a fresh one, so the next apply starts from what they kept. To see what the live module holds, end the session first: reads inside it show the working copy (from the vendor reference, not run here).
- `merged: false` gives no reason in the response: Studio shows it in a dialog. Ask the user what it says. Do not retry the same file. Fix the cause with another apply and merge the new path, or end the session, start a new one and apply again without the cause (from the vendor reference, not run here).
- After the merge, a flow that is open in Studio keeps its old drawing until the user leaves it and comes back. Say so.
- `omlPublish` only when the user asks to publish. It publishes the live module, so merge first, and it needs a permission the user grants in Studio; `status: "blocked"` is a result to report, not to work around.
- `omlReset` and `endOmlEditSession` throw unmerged edits away for good: if the user might want the work, merge first. A reset that answers `discardedChanges: false` had nothing to discard and leaves the session open (from the vendor reference, not run here).
- `omlRefreshReferences` belongs outside an edit session: before `startOmlEditSession`, or after the merge and `endOmlEditSession`. Inside one it discards unmerged edits, or leaves you on a copy without the refreshed references (from the vendor reference, not run here).

## 7. After publishing

Confirm the browser is on the new build before testing behaviour: assert on something this change added or changed, such as a new label or the changed CSS as served. Do not add a marker element to the module for this. See [Evidence and review](evidence.md).

## When it fails

| What you see | Cause | Do |
|---|---|---|
| Tool error mentioning a type or member | Compile error | Check the member in the `servicestudio-mcp-oml` docs |
| Tool error with `restrictionErrors`, such as `while loops are not allowed` | C# the server's contract does not accept | Rewrite it as the table at the end of [Writing generators](generators.md) says. `lint` finds most of these offline |
| Tool error mentioning `Console`, `System` or an import | Sandbox | Remove it. .NET types need no namespace; OutSystems types are written in full |
| Your own guard message | Wrong input or the module is not in the expected state | Fix the input, or stop and tell the user |
| `No OML edit session is started` | No edit session is open on the module | `startOmlEditSession`, section 2 |
| `Oml Tool cannot be used outside OutSystems Service Studio` | The Studio installation, not your code (from the vendor reference, not run here) | Report it; do not rewrite the lambda |
| `Expected exactly one … found 0` | The name or owner is wrong | Read the element again; do not guess a second name |
| Empty message, nothing saved | With an `exceptionStackTrace`, your code threw an exception without a message; the trace says where. Without one, the runner crashed | Apply stages one at a time, then halve the failing stage. Usual causes are listed at the end of [Writing generators](generators.md) |
| Clean, saved, but nothing changed | The lambda did not reach the model | Read back; check the lookups |
| Saved with a new error | Invalid candidate | Do not merge. Fix forward with another lambda, or give the candidate up with `endOmlEditSession` and start again |
| A new `InvalidIconLibrary` error after editing the theme style sheet | The validator reports it after any write to the theme's style sheet *(checked)*; it is not about your CSS | Leave the icon library alone; the vendor reference records that such edits still merge and publish. Pass `--expect InvalidIconLibrary` to `verify_candidate.py`, and name it in the report as the validator's |

A message of 9,000 characters came back whole *(checked)*, so a guard can say exactly what it found.

## Other setups

- Studio on another machine: the `outsystems-remote-apply-and-test` skill covers the connection. Confirm access to Studio and access to the published app separately.
- Designs in Figma: read the frame as the source for section 1 of [Native components](native.md). Generated web code from a design tool is a picture of the design, not something to paste into the module.
- Keep addresses, credentials and environment names in the project, never in a generator or in this skill.

Public references: [O11 MCP setup](https://success.outsystems.com/documentation/11/outsystems_mcp/get_started_with_outsystems_mcp/) · [O11 MCP contract](https://github.com/OutSystems/outsystems11-mcp).
