# Native design and changes

## From a frame to a model

Record the frame or accepted design, viewport, user goal, interactions and empty/loading/failure states. Identify where data originates. A design may show a button without specifying which component owns its state. Decide this before generating code.

| Design decision | Model decision | Observable check |
|---|---|---|
| A control used by one screen | Native widget and screen action | Follow On Click to the expected action |
| A reusable visual group | Block definition, typed inputs and per-use instance | Change one instance input and inspect that usage |
| A child requests a parent-owned operation | Named event, typed arguments, instance handler | Trigger it from the second row or second instance |
| A form has Save and Cancel | Keep transient values in the editing scope | Cancel leaves saved values intact; Save commits once |
| Data depends on a filter | Identify a local derivation or a server-backed query | Change the filter and inspect the exact records |

Prefer meaningful element names. In generated UI, preserve existing names and keys used by tests, expressions or consumers. Review list bindings in the scope of the current row. On the instance, pass event arguments in the parent's handler scope. For an entity identifier, preserve its actual model type. Look at existing parameters rather than guessing Integer or Text.

## Native logic and integration

Represent an action as nodes plus edges. A node drawn below another still needs a valid execution connection. Inspect both branches of a condition and the action's output and exception paths. When generating a call, distinguish invoking a client action from invoking a server action. Read mandatory parameters, their types and corresponding bindings. Keep presentation-only JS small and document lifecycle cleanup for native browser resources.

## Regeneration and refactoring

Classify the target as hand-maintained, wholly generated, or a generated part inside a hand-maintained owner. Change the smallest owned part. Resolve an existing event or parameter before creating one; preserve public identities, inputs, consumers and type compatibility. A second application on the same candidate should preserve element identities and observable behavior.

For an adapter removal, inspect nodes, callers, arguments, conditions, lifecycle bindings, side effects and exception behavior. Rewire only a proven forwarding-only case. Retain behavior-bearing adapters or migrate their behavior explicitly and test it. Inspect referenced modules before retiring a public element. Separate unrelated cleanup from feature delivery.

## Worked example

In the fictional MusicCatalogue module, a block on the catalogue screen contains PlayPreview. Its existing PreviewRequested event carries the current track key. The parent already has StartPreview. The sample helper binds those two relationships. It resolves the flow, block, button, screen, instance and action by name in scope. It refuses a conflicting destination and leaves every action body intact. The row expression supplies the event input. The event input feeds the screen action input. Compare the existing argument mappings before generating because this helper owns those two bindings. Use another recipe for multi-argument events.
