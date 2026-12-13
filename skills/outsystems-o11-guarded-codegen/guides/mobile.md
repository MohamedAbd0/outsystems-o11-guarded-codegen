# Mobile modules

Read this when the module's `moduleType` is `Mobile` or `MobileLibrary`. The rest of the skill is expected to apply as written: the vendor reference gives one Model API for Reactive and Mobile modules (`eSpace.MobileFlows`, `IMobileScreen`, `IMobileBlock`, the same widget types), so the generators, `lint`, the tools and the loop should not change. The first compile check on a Mobile module is what confirms that.

**Nothing in this guide was run on a Mobile module.** It was written from three sources, and each statement says which:

- *Code Quality*: a pattern from OutSystems' [patterns page](https://success.outsystems.com/documentation/11/monitoring_and_troubleshooting_apps/manage_technical_debt/code_analysis_patterns/), read word for word in December 2026.
- *Docs extract*: OutSystems' mobile documentation, read only as a summary. Treat it as a pointer, and confirm it on the page before relying on it.
- *Vendor reference*: the vendor's skill. Let the compile check confirm each member.

Run the compile check and the dry run on the Mobile module before trusting any lambda there.

## 1. What a generator does differently

Mobile apps keep data on the device and talk to the server through a sync. These Code Quality patterns apply to Mobile apps, and each one changes what a generator emits.

| Pattern (Code Quality) | In a generator |
|---|---|
| Non-optimized local data fetch | Do not read local storage in On Initialize, On Ready or On Render. Read it through a screen aggregate, which fetches while the screen renders: `screen.CreateScreenAggregate(true, "GetTracks")`, where the first argument is `true` for local storage (vendor reference). A fetch that depends on another starts from On After Fetch |
| Server requests in client events | When the module already has a local entity for the data, the screen reads that entity. Server requests are for the sync and for transactions that need the server |
| Incorrect offline sync method, No asynchronous offline sync | Start a sync with `TriggerOfflineDataSync`, which runs in the background; find it with `getActionNames` before using it. The page names an `OnSyncComplete` event for reacting to the end of a sync, but this guide did not establish where it lives in a module: read how the module already handles it first. Never emit a call node to `OfflineDataSync` itself (docs extract: called in a flow, it blocks the screen). A new sync step goes inside `OfflineDataSync`, which the module's developer owns: ask before editing it |
| Complex splash screen | Add nothing to the splash screen: no block, no server call, no logic |
| Long server requests timeout | Leave the server request timeout at its default. The page reports one raised above 10 seconds |
| Not addressing bad network and server connection | Logic that depends on the connection reads `GetNetworkStatus` rather than a yes-or-no flag. Find the action with `getActionNames` before using it |
| CSS in the screen's style sheet | Same rule as on Reactive, with a stronger reason: on Mobile it causes a flicker between screens. Rules go in the theme |
| Large image, Large resource | Keep an image or resource the generator adds small. The page's thresholds are 150 KB and 500 KB, and 1024 px for an image |

Docs extract: a long list starts with a small page of records and loads more from the List's On Scroll Ending event. This sits beside the record limit in [Native components](native.md), section 7.

## 2. What to report and not patch

These patterns are about how the app is divided, which a UI generator does not decide. When you see one in what you read, name it in the report and change nothing.

- **Not taking advantage of local storage**: a screen that loads everything through server data actions.
- **Non-optimized local storage**: local entities copied whole from the server, or needing joins. The page asks for the fewest attributes, denormalised.
- **Client and server-side Entities and logic aren't isolated**: client and server entities and logic in one module.
- **Monolithic mobile UI module**: every screen's content in one module instead of blocks from other modules.

Creating a local entity (`eSpace.CreateClientEntity`) and writing sync logic are data-model work. This skill does not cover them: use the vendor's skill, and agree the design with the user first.

## 3. Plugins

No OutSystems page about plugins was read for this guide, so it names no plugin action.

- A plugin's client actions are native under rule 1: use a call node, never JavaScript.
- List them with `getActionNames` (`objectType: "client"`); referenced actions are marked in the result (vendor reference).
- A lambda cannot add a dependency. When the plugin is not referenced, ask the user to add it with Manage Dependencies.
- If the plugin's list has an action that checks whether it is available, call it before the action that uses the device, and give the screen a native fallback.

## 4. What the checks do not cover

The browser test in [Evidence and review](evidence.md) runs the published screens in a browser. On a Mobile app that leaves out plugins, offline behaviour, the sync, local storage as the device keeps it, and the installed app itself. Report each of those as not run unless the user ran it on a device (docs extract: test on real devices and on a poor connection, not only in the browser).

Building the native app package is outside this skill.
