# Runtime boundaries

Use only the section relevant to the current feature. The examples describe a fictional music catalogue. Where a section mentions a browser adapter (the microphone, audio playback, the clipboard), that is custom code: house rule 1 accepts it only where nothing native does the job, kept as small as the capability requires and named in the report.

## Typed services

Capture a synthetic success response, an empty result and one meaningful failure. Map the wire names, model types, null/default semantics, nested lists, pagination and response identifiers. Verify what the native decoder actually accepts, then add explicit business validation where needed. Keep service calls and credentials on the server side as appropriate to the application contract. Preserve existing service configuration and response callbacks on regeneration. Bind UI state to typed values, including server-confirmed identifiers for writes or feedback. Preserve entered values when an operation fails. Check the actual API contract before replaying a write with an uncertain outcome.

## Overlapping work, navigation and view handoff

Assign a generation or operation ID to each independent interaction. Capture the identity before an await. After each await, verify that the view, record and operation still match before writing state. Retire outstanding work on cancellation, replacement and disposal. Distinguish cancelling the local wait from cancelling backend work. Test A delayed, open B, complete B, then release A. Assert that A cannot overwrite B or clear B's busy state.

For compact/full views, define which identity and draft survive the transition and which ephemeral fields reset. Restore once, acknowledge after successful restoration, and make repeated signals harmless. If window messaging is needed, validate the expected origin, source and message shape. Test open, type, expand, collapse, restore, and dispose during a pending callback.

## Attachments and media

Keep native action state authoritative for selection and user intent. A file the user picks goes through the native Upload widget. Use a browser adapter only for what has no native widget: a microphone handle, an audio player, a clipboard operation. Set accepted types, sizes, service limits and permission UX from the target project. Release tracks, object URLs, timers and handlers on replacement, error and disposal. Test file A replaced by B while A is being read, denied microphone access, stopping playback during navigation and late events after stop. Verify binary payload integrity and the negotiated content type with fixtures. Track speech recognition language separately from UI and translation language where their supported sets differ.

## Rendering, links and fallback

Use native widgets for ordinary content and actions. If rich content is necessary, define the allowed schema, sanitize at the appropriate boundary, restrict link handling to accepted destinations and supply a readable fallback on rejected content. Test missing optional fields, unsupported media and unavailable services. Keep fallback data distinguishable from authoritative server records.
