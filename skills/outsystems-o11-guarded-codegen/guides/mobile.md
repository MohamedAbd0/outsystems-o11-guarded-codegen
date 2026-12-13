# Mobile modules

Read this when the module's `moduleType` is `Mobile` or `MobileLibrary`. The generators, `lint`, the tools and the loop work as on Reactive, because Mobile and Reactive modules share one Model API (`eSpace.MobileFlows`, `IMobileScreen`, `IMobileBlock`, the same widget types). *(checked)* on a newly created Mobile module with no screens of its own: a generator built with `lambda_kit` passed `lint`, the compile check and the dry run, with a screen, a List, an If widget, a button and a laid-out screen action, and `tools/list_blocks.cs` ran unchanged. `tools/wire_button.py` was not run on a Mobile module.

Each statement says where it comes from:

- *(checked)*: run on Service Studio 11 in December 2026, in memory with a final throw, on that one new module. Nothing was merged or published, and nothing ran on a device.
- *Code Quality*: a pattern from OutSystems' [patterns page](https://success.outsystems.com/documentation/11/monitoring_and_troubleshooting_apps/manage_technical_debt/code_analysis_patterns/), read word for word in December 2026.
- *Docs extract*: OutSystems' mobile documentation, read only as a summary. Treat it as a pointer, and confirm it on the page before relying on it.

Run the compile check and the dry run on the user's own Mobile module before trusting any lambda there.

## 1. What a generator does differently

Mobile apps keep data on the device and talk to the server through a sync. These Code Quality patterns apply to Mobile apps, and each one changes what a generator emits.

| Pattern (Code Quality) | In a generator |
|---|---|
| Non-optimized local data fetch | Do not read local storage in On Initialize, On Ready or On Render. Read it through a screen aggregate, which fetches while the screen renders: `screen.CreateScreenAggregate(true, "GetLocalTracks")`, where `true` means local storage, then `aggregate.AsDatabaseAggregate.CreateSource(localEntity)` and `SetMaxRecords("50")` *(checked)*. The empty state is an `IIfWidget` on `GetLocalTracks.IsDataFetched and GetLocalTracks.List.Empty` *(checked: resolves)*. A fetch that depends on another starts from On After Fetch |
| Server requests in client events | When the module already has a local entity for the data, the screen reads that entity. Server requests are for the sync and for transactions that need the server |
| Incorrect offline sync method, No asynchronous offline sync | Start a sync with a call node to `TriggerOfflineDataSync`, which runs it in the background. On the module checked it was the module's own action, with inputs `SyncUnit` and `DiscardPendingSyncUnits`; setting the call node's `Action` creates both arguments, and setting only `SyncUnit` adds no message *(checked)*. Never emit a call node to `OfflineDataSync` itself (docs extract: called in a flow, it blocks the screen). A new sync step goes inside `OfflineDataSync`, which the module's developer owns: ask before editing it. The end of a sync is the `OnSyncComplete` event (also `OnSyncStart` and `OnSyncError`, each with `SyncUnit`). On the module checked they belong to its own `OfflineDataSyncEvents` block, and the `Layout` and `LayoutBlank` blocks raise them again *(checked)*, so a screen reacts through the event handler of its layout block instance (not run) |
| Complex splash screen | Add nothing to the splash screen: no block, no server call, no logic. On the module checked the splash screen already held block instances and actions *(checked)*; leave them as they are |
| Long server requests timeout | Leave the server request timeout at its default. The page reports one raised above 10 seconds |
| Not addressing bad network and server connection | Logic that depends on the connection checks it rather than assuming it is there. The page names `GetNetworkStatus` for this. On the module checked, `GetNetworkStatus` ("Check if device is online") and `GetNetworkType` (the kind of connection) were both referenced client actions *(checked)*; their outputs were not read. Confirm them with `getActionNames` on the user's module |
| CSS in the screen's style sheet | Same rule as on Reactive, with a stronger reason: on Mobile it causes a flicker between screens. Rules go in the theme |
| Large image, Large resource | Keep an image or resource the generator adds small. The page's thresholds are 150 KB and 500 KB, and 1024 px for an image |

Docs extract: a long list starts with a small page of records and loads more from the List's On Scroll Ending event. This sits beside the record limit in [Native components](native.md), section 7.

## 2. What to report and not patch

These patterns are about how the app is divided, which a UI generator does not decide. When you see one in what you read, name it in the report and change nothing.

- **Not taking advantage of local storage**: a screen that loads everything through server data actions.
- **Non-optimized local storage**: local entities copied whole from the server, or needing joins. The page asks for the fewest attributes, denormalised.
- **Client and server-side Entities and logic aren't isolated**: client and server entities and logic in one module.
- **Monolithic mobile UI module**: every screen's content in one module instead of blocks from other modules.

Creating a local entity (`eSpace.CreateClientEntity` compiles and runs *(checked)*) and writing sync logic are data-model work. This skill does not cover them: use the vendor's skill, and agree the design with the user first.

## 3. Plugins

No OutSystems page about plugins was read for this guide.

- A plugin's client actions are native under rule 1: use a call node, never JavaScript.
- List them with `getActionNames` (`objectType: "client"`); each entry carries `IsReferenced`, which is `true` for an action from another module *(checked)*.
- A lambda cannot add a dependency. When the plugin is not referenced, ask the user to add it with Manage Dependencies.
- If the plugin's list has an action that checks whether it is available, call it before the action that uses the device, and give the screen a native fallback. On the module checked, the single sign-on plugin's actions included `CheckSSOPlugin` *(checked)*.

## 4. What the checks do not cover

The browser test in [Evidence and review](evidence.md) runs the published screens in a browser. On a Mobile app that leaves out plugins, offline behaviour, the sync, local storage as the device keeps it, and the installed app itself. Report each of those as not run unless the user ran it on a device (docs extract: test on real devices and on a poor connection, not only in the browser).

Building the native app package is outside this skill.
