"""Wire a button in a list row to an action on the screen that uses the block.

    python3 wire_button.py spec.json > patch.cs

Everything named in the spec must already exist; nothing is created, so no action gains
nodes and no layout is needed. The lambda sets the button's On Click to the block event
(passing the row's value) and binds that event, on one instance of the block, to a screen
action. It stops, saving nothing, when the button or the handler is already bound elsewhere,
when either already passes a different value, or when a value it sets does not resolve.
Running it again with the same spec sets the same bindings and values again.

Spec fields (all required, see examples/music_button.json):

  block_flow     UI flow that holds the block
  block          the block
  list           List widget inside the block
  button         Button inside that list
  event          block event the click raises; it must have exactly one input
  event_input    name of that input
  row_member     the row's value to send, e.g. GetTracks.List.Current.Track.Id
  screen_flow    UI flow that holds the screen
  screen         the screen
  instance       name of the block's instance on that screen
  handler        screen action that handles the event; exactly one input, same type as the event's
  handler_input  name of that input

Python 3.9+, standard library.
"""
import argparse
import json
from pathlib import Path
import re
import sys
from string import Template

NAMES = ("block_flow", "block", "list", "button", "event", "event_input",
         "screen_flow", "screen", "instance", "handler", "handler_input")
IDENTIFIER = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
ROW_MEMBER = re.compile(r"(?:[A-Za-z_]\w*\.)+Current(?:\.[A-Za-z_]\w*)+", re.ASCII)

LAMBDA = Template('''eSpace => {
    var library = eSpace.MobileFlows.SingleOrDefault(f => f.Name == $block_flow);
    if (library == null) throw new Exception("Flow not found: " + $block_flow);
    var component = library.Nodes.OfType<OutSystems.Model.UI.Mobile.IMobileBlock>()
        .SingleOrDefault(b => b.Name == $block);
    if (component == null) throw new Exception("Block not found: " + $block);
    var rows = component.GetAllDescendantsOfType<ServiceStudio.Plugin.NRWidgets.IList>()
        .SingleOrDefault(w => w.Name == $list);
    if (rows == null) throw new Exception("List not found or not unique in the block: " + $list);
    var control = rows.GetAllDescendantsOfType<ServiceStudio.Plugin.NRWidgets.IButton>()
        .SingleOrDefault(w => w.Name == $button);
    if (control == null) throw new Exception("Button not found or not unique in the list: " + $button);
    var signal = component.Events.SingleOrDefault(e => e.Name == $event);
    if (signal == null) throw new Exception("Block event not found: " + $event);
    if (signal.InputParameters.Count() != 1) throw new Exception("The event must have exactly one input.");
    var payload = signal.InputParameters.Single();
    var ui = eSpace.MobileFlows.SingleOrDefault(f => f.Name == $screen_flow);
    if (ui == null) throw new Exception("Flow not found: " + $screen_flow);
    var page = ui.Nodes.OfType<OutSystems.Model.UI.Mobile.IMobileScreen>()
        .SingleOrDefault(s => s.Name == $screen);
    if (page == null) throw new Exception("Screen not found: " + $screen);
    var use = page.GetAllDescendantsOfType<OutSystems.Model.UI.Mobile.Widgets.IMobileBlockInstanceWidget>()
        .SingleOrDefault(w => w.SourceBlock == component && w.Name == $instance);
    if (use == null) throw new Exception("Instance of the block not found on the screen: " + $instance);
    var receiver = page.ScreenActions.SingleOrDefault(a => a.Name == $handler);
    if (receiver == null) throw new Exception("Screen action not found: " + $handler);
    if (receiver.InputParameters.Count() != 1) throw new Exception("The handler must have exactly one input.");
    var accepted = receiver.InputParameters.Single();
    var subscription = use.EventHandlers.Single(h => h.Event == signal);
    if (payload.Name != $event_input || accepted.Name != $handler_input ||
        payload.DataType == null || !payload.DataType.Equals(accepted.DataType))
        throw new Exception("Unexpected event or handler signature.");
    if (control.OnClick.Destination != null && control.OnClick.Destination != signal)
        throw new Exception("Existing button destination differs.");
    if (subscription.Handler != null && subscription.Handler != receiver)
        throw new Exception("Existing instance handler differs.");
    var sentBefore = control.OnClick.Arguments.FirstOrDefault(a => a.Parameter == payload);
    if (sentBefore != null && sentBefore.Value != null && !string.IsNullOrEmpty(sentBefore.Value.Text)
        && sentBefore.Value.Text != $row_member)
        throw new Exception("The button already sends another value: " + sentBefore.Value.Text);
    var passedBefore = subscription.Arguments.FirstOrDefault(a => a.Parameter == accepted);
    if (passedBefore != null && passedBefore.Value != null && !string.IsNullOrEmpty(passedBefore.Value.Text)
        && passedBefore.Value.Text != $event_input)
        throw new Exception("The handler already receives another value: " + passedBefore.Value.Text);

    if (control.OnClick.Destination == null) control.OnClick.Destination = signal;
    var sent = control.OnClick.SetArgumentValue(payload, $row_member);
    if (sent.Value == null || sent.Value.Type == null)
        throw new Exception("The row value did not resolve: " + $row_member);
    if (subscription.Handler == null) subscription.Handler = receiver;
    var passed = subscription.SetArgumentValue(accepted, $event_input);
    if (passed.Value == null || passed.Value.Type == null)
        throw new Exception("The handler argument did not resolve: " + $event_input);
}''')


def generate(spec):
    required = set(NAMES) | {"row_member"}
    if not isinstance(spec, dict) or set(spec) != required:
        raise ValueError("Use exactly the fields in the example specification.")
    for key, value in spec.items():
        pattern = ROW_MEMBER if key == "row_member" else IDENTIFIER
        if not isinstance(value, str) or not pattern.fullmatch(value):
            expected = "a row value such as GetTracks.List.Current.Track.Id" if key == "row_member" else "a plain name"
            raise ValueError(f"Unsupported {key}: expected {expected}")
    return LAMBDA.substitute({key: json.dumps(value) for key, value in spec.items()})


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("spec", type=Path)
    args = parser.parse_args()
    try:
        sys.stdout.buffer.write(generate(json.loads(args.spec.read_text(encoding="utf-8-sig"))).encode("utf-8"))
    except (OSError, ValueError) as exc:
        parser.exit(2, f"{exc}\n")
