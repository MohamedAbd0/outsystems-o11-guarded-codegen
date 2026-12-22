# outsystems-o11-guarded-codegen

An agent skill for Claude Code and Codex that changes OutSystems 11 Reactive and Mobile modules through small, tested Python generators.

You describe the change. The agent writes a Python file that prints one C# lambda, tests it offline, tries it on Service Studio without saving, and applies it through the Service Studio MCP. Merge waits for your yes, and publish for your request.

**Status:** written for MCP contract 6 and run on Service Studio 11.55.100 (contract 2) without saving. A full apply, merge and publish has not been run yet: see [What was tested](#what-was-tested).

https://github.com/user-attachments/assets/c2904101-7f6c-43ad-9868-403f4bba1697

The video lists ten ways an AI edit can go wrong, then shows how the skill deals with each one (1:56, sound effects only). It is an animation, not a recording of Service Studio. If it does not play here, [download it](https://github.com/MohamedAbd0/outsystems-o11-guarded-codegen/raw/main/media/guarded-codegen.mp4).

[Install](#install) · [Use](#use) · [What a generator looks like](#what-a-generator-looks-like) · [How a change goes](#how-a-change-goes) · [House rules](#house-rules) · [What is inside](#what-is-inside) · [Limits](#limits) · [What was tested](#what-was-tested) · [Credits](#credits)

## Why use it

- **Mistakes surface before anything is saved.** Offline tests and `lint`, then a compile check and a dry run on Studio.
- **Work done by hand is not overwritten.** A guard compares the old value first and stops the patch when it differs.
- **A second run does not quietly create `PlayButton2`.** It changes nothing, or it refuses.
- **The result reads like a developer built it.** Native widgets, reusable blocks, names that say what things are for, and action flows laid out as trees.
- **Changes live in Git.** The same generator prints the same lambda, so it can be re-applied after a reset.
- **The report says what was not checked**, not only what passed.

These points describe what the skill does. No test compares it with working without it.

## Install

```bash
npx skills add MohamedAbd0/outsystems-o11-guarded-codegen
```

It asks where to install and for which agents. Choose **Global** to have the skill in every project, then start a new agent session. It needs [Node.js](https://nodejs.org) 22.20 or later.

| To | Run |
|---|---|
| Update | `npx skills update outsystems-o11-guarded-codegen` |
| Remove | `npx skills remove outsystems-o11-guarded-codegen` |

<details>
<summary>Install without Node.js</summary>

Claude Code, on macOS or Linux:

```bash
git clone https://github.com/MohamedAbd0/outsystems-o11-guarded-codegen.git
mkdir -p ~/.claude/skills
cp -R outsystems-o11-guarded-codegen/skills/outsystems-o11-guarded-codegen ~/.claude/skills/
```

For Codex, use `~/.agents/skills` in place of `~/.claude/skills`. On Windows, copy the same folder by hand to `%USERPROFILE%\.claude\skills` or `%USERPROFILE%\.agents\skills`.

To update, delete the installed folder, run `git pull` in the clone and copy again.

</details>

**To use it you also need**

- Python 3.9 or later, with nothing to install on top.
- To reach a module: Service Studio 11 with its [MCP server](https://success.outsystems.com/documentation/11/outsystems_mcp/get_started_with_outsystems_mcp/) connected to your agent. Without it the skill still writes and tests generators offline.
- Recommended: the vendor's [`servicestudio-mcp-oml`](https://github.com/OutSystems/outsystems11-mcp) skill, the full Model API reference.

## Use

Ask for the change in your own words, with the names of the module and the elements. For example:

- "In MusicCatalogue, build a `TrackCard` block with a title and a Play button, and place it twice on the `Catalogue` screen."
- "The Play button in each row of `TracksList` must call `StartPreview` on the screen."
- "Audit the theme and tell me which colours and sizes are not unified. Don't change anything."

To see what it produces without Studio, run the example generator and check its output:

```bash
git clone https://github.com/MohamedAbd0/outsystems-o11-guarded-codegen.git
cd outsystems-o11-guarded-codegen/skills/outsystems-o11-guarded-codegen
python3 examples/build_track_card.py > /tmp/patch.cs
python3 tools/lambda_kit.py lint /tmp/patch.cs
```

`lint` answers `clean`. The other commands are in [`SKILL.md`](skills/outsystems-o11-guarded-codegen/SKILL.md#tools).

## What a generator looks like

A generator is a short Python file. This one sets the title of a screen:

```python
"""Give the Catalogue screen its title. A repeat run refuses: a title that has a value stops the patch."""
import sys
from lambda_kit import find, lint, os_text, require_resolved, require_unset

UI = "ServiceStudio.Plugin.NRWidgets."
SCREEN = "OutSystems.Model.UI.Mobile.IMobileScreen"

code = "eSpace => {\n" + "\n".join([
    find("flow", "eSpace.MobileFlows", "MainFlow", "UI flow"),            # stop unless exactly one is found
    find("screen", f"flow.Nodes.OfType<{SCREEN}>()", "Catalogue", "screen"),
    find("title", f"screen.GetAllDescendantsOfType<{UI}IExpression>()", "PageTitle", "expression"),
    require_unset("title.Value", "PageTitle"),                             # stop if someone already set it
    f"title.SetValue({os_text('New releases')});",                         # the one edit
    require_resolved("title.Value", "PageTitle"),                          # stop if the expression is broken
]) + "\n}"

problems = lint(code)
if problems:
    sys.exit("\n".join(problems))
print(code)
```

It prints the lambda that Service Studio runs. Every lookup and guard comes before the edit, so a module that is not in the expected state is left untouched:

```csharp
eSpace => {
var flowFound = eSpace.MobileFlows.Where(flowItem => flowItem.Name == "MainFlow").ToList();
if (flowFound.Count != 1) throw new Exception("Expected exactly one UI flow named MainFlow, found " + flowFound.Count);
var flow = flowFound[0];
// ... the screen and the PageTitle expression are found the same way ...
if (title.Value != null && !string.IsNullOrEmpty(title.Value.Text) && title.Value.Text != "\"\"")
    throw new Exception("PageTitle already has a value: " + title.Value.Text);
title.SetValue("\"New releases\"");
if (title.Value == null || title.Value.Type == null)
    throw new Exception("PageTitle did not resolve: " + (title.Value == null ? "(not set)" : title.Value.Text));
}

```

The agent writes files like this one for you. `lambda_kit.py` gives it the helpers, and [`guides/generators.md`](skills/outsystems-o11-guarded-codegen/guides/generators.md) has a longer example with two languages and a CSS edit.

## How a change goes

A check that fails sends the work back to the generator, and nothing below it runs.

```mermaid
flowchart TD
    request["Design or change request"] --> generator["Python generator<br/>prints one C# lambda"]
    subgraph offline["On your machine: Studio is not touched"]
        tests["Unit tests and lint<br/>catch: quoting, guard order, house rules"]
    end
    subgraph unsaved["On Studio: nothing is saved"]
        compile["Compile check<br/>catches: a member or type that does not exist"]
        dryrun["Dry run and before/after comparison<br/>catches: a lookup that finds nothing, new errors"]
    end
    subgraph session["Edit session: saved as a candidate, can still be discarded"]
        apply["Apply and read back<br/>catches: a change that did not save as intended"]
    end
    subgraph module["The module"]
        merge["Merge<br/>only when the user accepts"]
        publish["Publish and browser test<br/>only when the user asks"]
    end
    generator --> tests --> compile --> dryrun --> apply --> merge --> publish
```

On a Mobile app the browser test leaves out plugins, offline use, the sync and the installed app.

## House rules

1. **Native first.** Widgets, blocks, actions and theme CSS. JavaScript or custom HTML only for what nothing native does: one small piece, in one named place, explained in the report. A third-party library or a module-wide Script needs your approval first.
2. **Build each component once and reuse it.** A design becomes blocks with typed inputs and events.
3. **Name everything after its job.** `PlayButton`, `TogglePlay`, `IsPlaying`; never `Button2`.
4. **Lay every action out as a tree.** Generated nodes are arranged, never left stacked.
5. **Build the least that works.** Nothing unrequested, and reuse before building. Checks are never cut.

`lint` checks rules 1, 3 and 4 on the emitted code. It also reports C# that MCP contract 6 rejects, a new name nobody checked is free, inline styles, and `GetUserId()` passed as an argument. Rules 2 and 5 are covered by the guides and a review format.

## What is inside

Everything the agent loads is in [`skills/outsystems-o11-guarded-codegen/`](skills/outsystems-o11-guarded-codegen/). Start with [`SKILL.md`](skills/outsystems-o11-guarded-codegen/SKILL.md): the rules, the loop for one change, and which guide to read.

**Guides**

| Guide | Covers |
|---|---|
| [`generators.md`](skills/outsystems-o11-guarded-codegen/guides/generators.md) | Writing a generator: quoting, guards, stages, deletion, tests |
| [`native.md`](skills/outsystems-o11-guarded-codegen/guides/native.md) | Design to native widgets, reusable blocks, names, action flows |
| [`theme.md`](skills/outsystems-o11-guarded-codegen/guides/theme.md) | Theme audit, repeated values into variables, moving CSS into the theme |
| [`mobile.md`](skills/outsystems-o11-guarded-codegen/guides/mobile.md) | Mobile modules: local storage, sync, plugins |
| [`studio.md`](skills/outsystems-o11-guarded-codegen/guides/studio.md) | The MCP calls in order, from compile check to publish, and failures |
| [`evidence.md`](skills/outsystems-o11-guarded-codegen/guides/evidence.md) | Before/after comparison, browser tests, independent and lean review |
| [`runtime.md`](skills/outsystems-o11-guarded-codegen/guides/runtime.md) | REST contracts, overlapping requests, files and media |

**Tools**

| Tool | Does |
|---|---|
| `lambda_kit.py` | The library every generator imports: quoting, lookups, guards, CSS edits, tree layout, `lint`, compile-check and dry-run wrappers |
| `wire_button.py` | Ready generator: list-row button → block event → screen action |
| `verify_candidate.py` | Compares Studio's diagnostics before and after a change |
| `list_blocks.cs` | Lists every reusable block in the module and its references |
| `list_styles.cs` | Reports every style sheet and inline style in the module |
| `audit_styles.py` | Finds what is not unified in that report, offline |

`examples/` holds a worked generator and sample inputs, `checks/` the offline tests, and `evals/` six test tasks for the skill. Every example uses fictional data, mostly a music catalogue; nothing comes from a customer or a real project.

## Limits

- OutSystems 11 only, and Reactive and Mobile modules only. Traditional Web modules are not covered.
- It builds screens, blocks, client logic and theme CSS. The data model and server logic are left to the vendor's skill.
- `lint` reads the lambda as text. It catches the shapes it knows and can miss others, so the compile check and the dry run on Studio still decide.
- The commands in this page are written for macOS and Linux. On Windows use `python` where they say `python3`.

## What was tested

| Where | Result |
|---|---|
| Offline | 111 tests pass |
| Service Studio 11.55.100 (MCP contract 2) | The example, layout, style and theme tools ran on a real Reactive module in memory, nothing saved |
| MCP contract 6 | Written for it, and the emitted C# passed the checker that ships with Service Studio. Not run: no contract 6 server was available |
| Apply, merge and publish | Not run from start to finish |

The full record, with every limit, is in [VERIFICATION.md](VERIFICATION.md).

To run the tests, from a clone of this repository:

```bash
cd skills/outsystems-o11-guarded-codegen
python3 -m unittest discover -s checks -p 'test_*.py'
```

## Credits

Everything taken from these sources is restated in this skill's own words.

| Source | Used for |
|---|---|
| OutSystems [`servicestudio-mcp-oml`](https://github.com/OutSystems/outsystems11-mcp) (MIT) | Statements marked "from the vendor reference", as of its 16 December 2026 version (contract 6) |
| OutSystems [Code Quality patterns](https://success.outsystems.com/documentation/11/monitoring_and_troubleshooting_apps/manage_technical_debt/code_analysis_patterns/), read in December 2026 | Section 7 of `native.md`, the Mobile patterns in `mobile.md`, and two `lint` checks. Counting `CustomStyle` as an inline style is this skill's own reading |
| OutSystems pages on [mobile best practices](https://success.outsystems.com/documentation/best_practices/development/outsystems_mobile_best_practices/) and [offline sync](https://success.outsystems.com/documentation/11/building_apps/data_management/mobile_performance_strategies_and_offline_optimization/implementing_offline_sync/) | Links in `mobile.md`; read only as summaries |
| OutSystems [`osui-theme-migration`](https://github.com/OutSystems/outsystems-ui) (BSD-3-Clause) | A link in `theme.md` for moving to OutSystems UI 3; nothing is copied |
| [Ponytail](https://github.com/DietrichGebert/ponytail) by DietrichGebert (MIT) | Rule 5 and the lean review |
| [arafet-zouari/Outsystems_Skills](https://github.com/arafet-zouari/Outsystems_Skills), [byahkby/outsystems-mcp-development](https://github.com/byahkby/outsystems-mcp-development) | Ideas for the notes on data-view states, accessibility, and looking for OutSystems UI patterns first |

## License

[MIT](LICENSE)
