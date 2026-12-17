# Native components

How a design becomes OutSystems widgets, blocks, events and action flows, following the house rules in `SKILL.md`. The complete worked example is `examples/build_track_card.py`: read it next to this guide.

## 1. Map the design to native elements

Start from the frame or mock-up: note each visible part, what the user can do with it, and its empty, loading and failure states. For a part that shows fetched data, the loading and empty states are `IIfWidget`s on the aggregate's `IsDataFetched` and `List.Empty` (the condition resolved on a Mobile module's local aggregate *(checked)*), and the empty one tells the user what to do next. When the design leaves these states out, follow what the module's other lists do and say so in the report. Then choose a native element for each part.

| In the design | Native element | How |
|---|---|---|
| Box, section, row, column | `IContainer` | Classes with `SetStyle(os_text("card card-wide"))` |
| Text that changes or is translated | `IExpression` | `SetValue(...)`; two languages with `choose()` |
| Fixed text | `ITextWidget` | `.Text = "..."` |
| Button | `IButton` | `OnClick.Destination` = a screen action or a block event |
| Link, navigation | `ILink` | `OnClick.Destination` = a screen |
| Repeating rows | `IList` | `SetSource("GetTracks.List")`, row widgets inside |
| Show or hide by condition | `IIfWidget` | `SetCondition(...)`, then `TrueBranch` / `FalseBranch` |
| Form fields | `IForm` and `ILabel` around `IInput`, `ITextArea`, `IDropdown`, `ICheckbox`, `ISwitch`, `IRadioGroup` | `SetVariable(...)` on each input; `SetList(...)` on a dropdown |
| Icon, picture | `IIcon`, `IImage` | |
| Overlay | `IPopup`, `IPopover` | |
| Table | `ITableRecords` | |
| File picker | `IUpload` | |
| A group used in more than one place | A block and `IMobileBlockInstanceWidget` | Section 2 |
| Colours, spacing, typography | CSS classes in the theme | One `append_once("theme.StyleSheet", rules, ...)` for new rules, `replace_once(...)` to change one, `replace_each(...)` for repeated values ([Theme](theme.md)); one write per theme per lambda |

Container, Expression, Button, List and block instance were run on Studio *(checked)*; the other rows come from the API reference, so let the compile check confirm their members before relying on them.

When a widget from this table will not create, fix the call against the vendor's reference. Do not quietly build something else in its place: if it cannot be fixed, stop and tell the user which widget failed and what you propose instead.

Text in a second language has a native route besides `choose()`: the module's own translations (from the vendor reference, not run here). It is for fixed text in a Text widget, not for the Expression of the table above: `eSpace.GetOrCreateLocale(culture)` creates the locale and `text.CreateOrUpdateTranslation(culture, "Value", "...")` writes the translation of an `ITextWidget`. Other texts, such as a screen title, have ids you look up with `eSpace.ApplyToTextResources(...)`; the vendor's `examples/AddScreenTranslations.cs` shows a whole screen. No read tool shows translations, so read them back with a lambda that throws what `eSpace.GetAllDescendantsOfType<OutSystems.Model.ITranslation>()` returns. Use the mechanism the module already has: translations where it has locales, `choose()` where it switches on a flag of its own.

The widget types live in `ServiceStudio.Plugin.NRWidgets`, except `ITextWidget`, `IIfWidget` and `IMobileBlockInstanceWidget`, which are in `OutSystems.Model.UI.Mobile.Widgets`. Write them fully qualified: a bare `IExpression` is a different type with the same name. The compile check usually catches it; the vendor reference records cases where it takes the runner down instead.

When a part has no native element (drawing on a canvas, the microphone, the clipboard), custom code is accepted within the limits of house rule 1:

- Look first: the table above, the `list_blocks.cs` report, and the client actions the module already references. Write down what you ruled out; the report needs it.
- Keep only the browser call in the JavaScript node. Pass values in and out through its typed parameters, and leave conditions, state, messages and server calls to native nodes. Never put user data into HTML unescaped.
- Prefer a JavaScript node inside one named action to Advanced HTML, and either of them to a Script. A Script for the whole module, or a third-party library, needs the user's yes first.
- Put a comment in the generator that says what has no native equivalent, and have its tests call `lint(code, allow_custom_code=True)` so the exception is visible. They also assert how many custom-code elements the lambda creates, because the flag lifts the check for all of them. On the command line the same exception is `lambda_kit.py lint --allow-custom-code`.
- No custom-code element was run on Studio for this skill. Take the members from the vendor's reference and let the compile check confirm them.

## 2. Build once, reuse

Find out what exists before designing anything new. With an edit session open (see [Studio lifecycle](studio.md)), apply `tools/list_blocks.cs`: it throws a message listing every block in the module as `Flow/Block(inputs) raises events`, and every block in the references as `Module/Flow/Block` (OutSystems UI patterns are there). Nothing is saved.

Then decide, top to bottom:

1. A block in the module already does this → place an instance of it.
2. A referenced block does this → place an instance of it. OutSystems UI ships patterns for the common groups (a card, tabs, an accordion, an empty state, a tag, pagination, master-detail, a list row). Look for them in the `list_blocks.cs` report and use the names it prints: they differ between versions.
3. The group appears more than once, or has its own state or event → build one new block.
4. Otherwise → plain widgets inside the screen or block that owns them. A block for a group that appears once and has no state or event of its own is flexibility nobody asked for (house rule 5).

A referenced block can be placed only when the module already references it: a lambda cannot add a dependency (from the vendor reference, not run here). Ask the user to add it in Manage Dependencies, then continue.

| Situation | Model | Check |
|---|---|---|
| A control used by one screen | Widget plus screen action | On Click leads to that action |
| A reusable visual group | Block with typed inputs, one instance per use | Change one instance's input; only that one changes |
| A child asks its parent to act | Block event with typed inputs; the parent binds a handler | Trigger it from the second row or second instance |
| A form with Save and Cancel | Keep edits in local variables until Save | Cancel leaves saved values alone |

In the generator, one stage builds the block and another places it; a data table decides how many instances there are. `build_track_card.py` builds `TrackCard` once and places it per entry in `CARDS`, and its test asserts exactly one `CreateBlock`.

Decide who owns each piece of state before generating. The block owns what only it shows (`IsPlaying`); the parent owns what several parts share, and receives requests through events.

## 3. Names

| Kind | Pattern | Good | Bad |
|---|---|---|---|
| Widget | role, then kind | `PlayButton`, `TrackTitle`, `CardFrame` | `Button1`, `Container`, `Expression2` |
| Block | the thing it shows | `TrackCard` | `Block1`, `NewBlock` |
| Action | verb first | `TogglePlay`, `StartPreview` | `Action1`, `OnClick` |
| Event | what happened or is requested | `PlayRequested` | `Event1` |
| Boolean | `Is`/`Has` | `IsPlaying` | `Flag`, `Temp` |
| If node Label | the question | `WasPlaying` | (empty) |
| Assign node Label | the effect | `StopPlaying` | (empty) |

- Pass the name when creating: `CreateWidget<...IButton>("PlayButton")`. An unnamed widget shows up in Studio as `Button`, `Button2`, …
- `CreateNode<T>("Name")` names call and trigger nodes. For If and Assign nodes the argument is ignored *(checked)*: set `.Label`.
- Names are identities. Tests, expressions and other modules refer to them, so a second run of the generator must produce the same names. Never build a name from a counter or a position.
- Creating something whose name is taken does not fail: the API silently returns `TrackCard2` *(checked)*. Look for the name first and throw. Widget names are shared across widget types: a second `PlayButton`, even a Container, comes back as `PlayButton2` *(checked)*, and so does a second call node of one name in an action *(checked)*, so comparing the returned `.Name` with the one you asked for catches it too: that is `require_name(var, name)`.

## 4. Widget trees

- Reactive and Mobile UI flows are `eSpace.MobileFlows`; blocks are `IMobileBlock` and screens `IMobileScreen` inside `flow.Nodes`.
- `CreateWidget<T>("Name")` works on a block, a screen, a container, a list, a button and an If branch.
- New elements are not always empty *(checked)*: a new screen has one default widget and a new button has one default child. Delete the button's child before giving it a label expression, or you ship both. A new block is empty. The vendor reference records the same default text child on a new Link and a new Label, and library blocks whose placeholders are not empty on a new instance: read an instance's `PlaceholdersContent` instead of assuming its names or that it is empty.
- A List inserts its own row level; widgets you create in the list land in each row.
- Style classes are an expression, so they need both quoting layers: `SetStyle(os_text("btn btn-primary"))`.
- A wrong expression does not throw. `SetValue("NoSuchName")` succeeds and stores an invalid expression *(checked)*. Put `require_resolved(...)` after each `SetValue`, and read the dry run's diagnostics.
- To find widgets, call `GetAllDescendantsOfType<T>()` on the block, screen, list or module *(checked)*. Do not walk `.Widgets` recursively: reading it on a leaf widget takes the runner down.
- Row expressions are written in the row's scope, for example `GetTracks.List.Current.Track.Id`.
- Accessibility is part of the build: bind each Label to its input (`label.TargetWidget = input`, vendor reference), give a button that shows only an icon an accessible name (an extended property named `aria-label`), and keep text as text, never as a picture of text. Let the compile check confirm the members.
- A new screen starts with the Registered role and every role of the module. To make it public, add `eSpace.AnonymousRole` to `screen.Roles`; do not set `AnonymousAccess`, which the merge drops. The validator's role warning is not proof either way: read the screen's roles on the live module after the merge (from the vendor reference, not run here). Which roles a generated screen keeps: section 7.

### Placing a block and wiring its events

```csharp
var use = host.CreateWidget<OutSystems.Model.UI.Mobile.Widgets.IMobileBlockInstanceWidget>("FeaturedCard");
if (use.Name != "FeaturedCard") throw new Exception("FeaturedCard is already taken: got " + use.Name);  // require_name()
use.SourceBlock = card;
use.SetArgumentValue(card.InputParameters.Single(input => input.Name == "Title"), "\"Copper Moon\"");
use.EventHandlers.Single(link => link.Event == playRequested).Handler = handler;
```

- An instance already has one `EventHandlers` entry for each event of its block, with no handler *(checked)*. Find it and set `Handler`; there is nothing to create.
- Arguments work the same way: setting `SourceBlock`, or the `Action` of a call node, creates one argument per input. Set their values with `SetArgumentValue`; never add a second (from the vendor reference).
- If the event has inputs, pass them on from that same `EventHandlers` entry: `entry.SetArgumentValue(handlerInput, "EventInputName")`. The expression is written in the handler's scope, so it is the event input's name.
- A button raises a block event directly: `button.OnClick.Destination = blockEvent`, then `button.OnClick.SetArgumentValue(eventInput, rowExpression)` *(checked)*. Do not add an action whose only job is to trigger the event. Use an action when there is logic, as `TogglePlay` has. When a click, a lifecycle event or a block event handler runs an action, it must be a screen action of the same screen or block: the API refuses a module client action there *(checked)*. Call the module action from a screen action.
- Keep the real type of identifiers. Read `.DataType` from the existing parameter instead of assuming Integer or Text; compare types with `.Equals`.

`tools/wire_button.py` covers the most common wiring (a button in a list row, an event with one input, a handler with one input) from a JSON spec, with all of these checks.

## 5. Action flows as a tree

Every node created through the API starts at the same point on the canvas *(checked: eight new nodes, one position)*. An action is only readable after it is arranged.

```csharp
var toggle = card.CreateScreenAction("TogglePlay");
var begin = toggle.CreateNode<OutSystems.Model.Logic.Nodes.IStartNode>();
var wasPlaying = toggle.CreateNode<OutSystems.Model.Logic.Nodes.IIfNode>();
wasPlaying.Label = "WasPlaying";
wasPlaying.SetCondition("IsPlaying");
...
begin.Target = wasPlaying;
wasPlaying.TrueTarget = stop;
wasPlaying.FalseTarget = play;
// then, from Python: {layout("toggle")}
```

- A new action has no nodes: create its Start and End.
- Create and name the nodes, connect them (`Target`, `TrueTarget`, `FalseTarget`), then emit `layout("toggle")` in the same stage. It keeps Start where it is and runs the main path straight down. An If's False branch and each Switch condition get a column to the right of everything the earlier branches used, so no two branches share a column. A For Each body sits beside its node and the flow continues below it. A node where branches meet goes below the deepest branch, and exception handlers get their own columns on the right. *(checked on one flow with a For Each, a Switch, nested Ifs and a handler: 16 nodes, 16 positions.)* It changes positions only.
- Connect with the `Target` properties and let `layout()` place everything. Mixing manual connections with the `Below`/`ToTheRightOf` helpers has crashed the runner.
- Give every If both branches and make every path reach an End. The dry run reports a missing connector as an error on that node.
- `lint()` reports an action that gets nodes without a `layout()`, and an If or Assign without a Label. Two unlabelled Ifs both show as `If` in Studio and in diagnostics.
- `layout()` moves every node it can reach. Before adding nodes to an action that someone arranged by hand, ask the user whether the whole flow may be laid out again. If they say no, leave `layout()` out and give each new node a free spot beside the node it follows: `added.HorizontalPosition = previous.HorizontalPosition + 1800; added.VerticalPosition = previous.VerticalPosition;`. Then tell `lint()` which action keeps its drawing: `lint(code, keep_layout=("actionVariable",))`. Labels are still required.

## 6. Changing what already exists

Classify the target first: maintained by hand, wholly generated, or a generated part inside something maintained by hand. Change the smallest part the generator owns.

- Resolve an existing event, parameter or widget before creating one. Keep keys, names, public inputs and types.
- Bind to an action someone wrote by hand; never rebuild it.
- Move or edit a widget in place; do not delete and recreate it. A recreated widget silently loses its translations, and neither a read tool nor the validator shows that. `.Widgets` on a container, a link and a placeholder is an `OutSystems.Model.ISequence` with `MoveToStart`, `MoveToEnd`, `MoveBeforeSibling`, `MoveAfterSibling` and `SetOrderTo` (from the vendor reference, not run here).
- Removing a forwarding action is safe only when it does nothing but forward: inspect its nodes, callers, arguments and exception path first. Keep, or migrate with tests, anything that carries behaviour.
- A second run on the same module must leave identities and behaviour as they were: either it changes nothing, or it refuses.

## 7. What Code Quality reports

OutSystems' analyser, Code Quality (formerly AI Mentor Studio), reads every module, generated or not. The pattern names below are from its [patterns page](https://success.outsystems.com/documentation/11/monitoring_and_troubleshooting_apps/manage_technical_debt/code_analysis_patterns/) as read in December 2026. Nothing here was run through Code Quality for this skill, and member names without *(checked)* come from the vendor reference: let the compile check confirm them.

This section is about what the generator creates. A finding on something that was already in the module goes in the report, not in the patch.

| Pattern | In a generator |
|---|---|
| Inline CSS style | No `CustomStyle` and no extended property named `style`: use a class in the theme. `lint` reports both. A value that depends on row data (the width of a bar) has no class route: ask the user, then `lint(code, allow_inline_style=True)`. The page names the extended property; counting `CustomStyle` as well is this skill's reading of house rule 1. `audit_styles.py` finds existing ones ([Theme](theme.md)) |
| CSS in the screen's style sheet | Rules go in the theme, not in a screen's `StyleSheet`. To move existing ones, see [Theme](theme.md), section 2 |
| Server requests in client events | Do not call a server action from On Initialize, On Ready, On Render or On After Fetch. Loading through the screen's own aggregate or data action is this skill's suggestion; the page's advice is about mobile local storage ([Mobile modules](mobile.md)) |
| Multiple server requests (Aggregates or actions) inside Client Actions | One server call per client action. When a flow needs several, they belong in one server action: say so, and let the user decide who builds it |
| Visible disabled button | A button the user is not allowed to use is hidden (`SetVisible(...)` or an `IIfWidget`), not only disabled, and the server action checks the permission anyway. A button disabled while its own save runs is another case and stays visible |
| Avoid setting Anonymous Roles to access Screens, Avoid setting Registered Roles to access Screens | A screen the generator creates keeps only the roles the user names: remove `eSpace.RegisteredRole`, and ask rather than guess. On a module with no roles of its own there is nothing to give it instead: leave Registered and name the warning in the report. Never create a role to satisfy this: the vendor reference records that a new role is added to every existing screen. A screen that is public on purpose is still reported, so name it in the report |
| Insecure usage of GetUserId in client block parameters, Insecure usage of GetUserId function on client context | Never fill a block input or an action argument with `GetUserId()`: the server action reads the identity itself. `lint` reports it inside a `SetArgumentValue` |
| Missing descriptions on public element or parameter | A public block, and each of its inputs and events, gets a one-line `Description` of what it is for. Inputs named by convention (`Id`, `Name`) are exempt |
| Unlimited records in Aggregate | An aggregate the generator creates gets a limit (`SetMaxRecords("50")`). One that already exists without a limit goes in the report |
| Long undocumented flow | A screen action past 20 nodes is a reason to split it, not to keep adding nodes |
