"""Full builder for the fictional MusicCatalogue module: the TrackCard block, then two uses of it.

    python3 build_track_card.py > track_card.cs

Shows the house rules in one place: native widgets only, one component built once and placed
twice, every element named after its job, and the action's flow arranged as a tree.
Repeat runs refuse ("TrackCard already exists"): the block is wholly generated, so later
changes go in a targeted patch.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))  # where lambda_kit.py lives
from lambda_kit import choose, combine, cs, find, layout, lint, os_text, require_resolved

UI = "ServiceStudio.Plugin.NRWidgets."
NODE = "OutSystems.Model.Logic.Nodes."
BLOCK = "OutSystems.Model.UI.Mobile.IMobileBlock"
SCREEN = "OutSystems.Model.UI.Mobile.IMobileScreen"
INSTANCE = "OutSystems.Model.UI.Mobile.Widgets.IMobileBlockInstanceWidget"

# Where things go. Keep these in data, not inside the C#.
BLOCKS_FLOW, SCREEN_FLOW, SCREEN_NAME, HOST, HANDLER = "Components", "MainFlow", "Catalogue", "FeaturedArea", "StartPreview"
CARDS = (("FeaturedCard", "Copper Moon"), ("NewReleaseCard", 'Glass "Live" Harbour'))  # instance name, title


# ponytail: CardFrame gets the class "track-card" but no CSS rule. Add one to the theme with
# one append_once() when the card has a design.
def card_stage():
    """The component: typed input, event, state, one action and a native widget tree."""
    return f"""eSpace => {{
    {find("flow", "eSpace.MobileFlows", BLOCKS_FLOW, "UI flow")}
    if (eSpace.MobileFlows.SelectMany(anyFlow => anyFlow.Nodes.OfType<{BLOCK}>()).Any(known => known.Name == "TrackCard"))
        throw new Exception("TrackCard already exists");

    var card = flow.CreateBlock("TrackCard");
    var title = card.CreateInputParameter("Title");
    title.DataType = eSpace.TextType;
    var isPlaying = card.CreateLocalVariable("IsPlaying");
    isPlaying.DataType = eSpace.BooleanType;
    var playRequested = card.CreateEvent("PlayRequested");

    var toggle = card.CreateScreenAction("TogglePlay");
    var begin = toggle.CreateNode<{NODE}IStartNode>();
    var wasPlaying = toggle.CreateNode<{NODE}IIfNode>();
    wasPlaying.Label = "WasPlaying";
    wasPlaying.SetCondition("IsPlaying");
    var stop = toggle.CreateNode<{NODE}IAssignNode>();
    stop.Label = "StopPlaying";
    stop.CreateAssignment("IsPlaying", "False");
    var play = toggle.CreateNode<{NODE}IAssignNode>();
    play.Label = "StartPlaying";
    play.CreateAssignment("IsPlaying", "True");
    var announce = toggle.CreateNode<{NODE}ITriggerNode>("AnnouncePlay");
    announce.Event = playRequested;
    var done = toggle.CreateNode<{NODE}IEndNode>();
    begin.Target = wasPlaying;
    wasPlaying.TrueTarget = stop;
    wasPlaying.FalseTarget = play;
    stop.Target = done;
    play.Target = announce;
    announce.Target = done;
    {layout("toggle")}

    var frame = card.CreateWidget<{UI}IContainer>("CardFrame");
    frame.SetStyle({os_text("track-card")});
    var trackTitle = frame.CreateWidget<{UI}IExpression>("TrackTitle");
    trackTitle.SetValue("Title");
    {require_resolved("trackTitle.Value", "TrackTitle")}
    var playButton = frame.CreateWidget<{UI}IButton>("PlayButton");
    playButton.SetStyle({os_text("btn btn-primary")});
    foreach (var spare in playButton.Widgets.ToList()) spare.Delete();
    var playLabel = playButton.CreateWidget<{UI}IExpression>("PlayLabel");
    playLabel.SetValue({cs(choose("IsPlaying", "Stop", "Play"))});
    {require_resolved("playLabel.Value", "PlayLabel")}
    playButton.OnClick.Destination = toggle;
}}"""


def screen_stage():
    """Reuse: the same block placed once per entry in CARDS, each bound to the screen's own action."""
    placed = "\n".join(f"""    {{
        var use = host.CreateWidget<{INSTANCE}>({cs(name)});
        use.SourceBlock = card;
        use.SetArgumentValue(card.InputParameters.Single(input => input.Name == "Title"), {os_text(title)});
        use.EventHandlers.Single(link => link.Event == playRequested).Handler = handler;
        if (use.Name != {cs(name)}) throw new Exception({cs(name + " is taken on the screen: got ")} + use.Name);
    }}""" for name, title in CARDS)
    return f"""eSpace => {{
    {find("blocksFlow", "eSpace.MobileFlows", BLOCKS_FLOW, "UI flow")}
    {find("card", f"blocksFlow.Nodes.OfType<{BLOCK}>()", "TrackCard", "block")}
    {find("playRequested", "card.Events", "PlayRequested", "block event")}
    {find("screenFlow", "eSpace.MobileFlows", SCREEN_FLOW, "UI flow")}
    {find("screen", f"screenFlow.Nodes.OfType<{SCREEN}>()", SCREEN_NAME, "screen")}
    {find("host", f"screen.GetAllDescendantsOfType<{UI}IContainer>()", HOST, "container")}
    {find("handler", "screen.ScreenActions", HANDLER, "screen action")}
    if (screen.GetAllDescendantsOfType<{INSTANCE}>().Any(known => known.SourceBlock == card))
        throw new Exception("TrackCard is already on the screen");
    if (handler.InputParameters.Any()) throw new Exception({cs(HANDLER + " must take no inputs: PlayRequested sends none")});
{placed}
}}"""


def patch():
    return combine(card_stage(), screen_stage())


if __name__ == "__main__":
    code = patch()
    problems = lint(code)
    if problems:
        sys.exit("\n".join(problems))  # a lambda that breaks the house rules never leaves the generator
    # Bytes, not print: Arabic survives any console encoding, and the code must end with "}" alone.
    sys.stdout.buffer.write(code.encode("utf-8"))
