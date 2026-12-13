"""Builds the header of the Favourites screen in the fictional TuneShelf module.

    PYTHONPATH=../../tools python3 build_favourites_header.py > favourites_header.cs

Input for the lean-review test: it passes lint (not run on Studio) and builds more than the request needs.
"""
import sys

from lambda_kit import combine, cs, find, layout, lint, os_text, require_resolved

UI = "ServiceStudio.Plugin.NRWidgets."
NODE = "OutSystems.Model.Logic.Nodes."
BLOCK = "OutSystems.Model.UI.Mobile.IMobileBlock"
SCREEN = "OutSystems.Model.UI.Mobile.IMobileScreen"
INSTANCE = "OutSystems.Model.UI.Mobile.Widgets.IMobileBlockInstanceWidget"


def header_stage(flow_name="Components", size="Wide"):
    return f"""eSpace => {{
    {find("flow", "eSpace.MobileFlows", flow_name, "UI flow")}
    if (eSpace.MobileFlows.Single(sameFlow => sameFlow.Name == {cs(flow_name)}).Nodes.OfType<{BLOCK}>().Any(known => known.Name == "FavouritesHeader"))
        throw new Exception("FavouritesHeader already exists");
    var header = eSpace.MobileFlows.Single(sameFlow => sameFlow.Name == {cs(flow_name)}).CreateBlock("FavouritesHeader");
    var headerSize = header.CreateInputParameter("HeaderSize");
    headerSize.DataType = eSpace.TextType;
    var lastOpened = header.CreateLocalVariable("LastOpened");
    lastOpened.DataType = eSpace.DateTimeType;
    var shuffleRequested = header.CreateEvent("ShuffleRequested");
    var skipRequested = header.CreateEvent("SkipRequested");

    var raiseShuffle = header.CreateScreenAction("RaiseShuffle");
    var begin = raiseShuffle.CreateNode<{NODE}IStartNode>();
    var announce = raiseShuffle.CreateNode<{NODE}ITriggerNode>("AnnounceShuffle");
    announce.Event = shuffleRequested;
    var done = raiseShuffle.CreateNode<{NODE}IEndNode>();
    begin.Target = announce;
    announce.Target = done;
    {layout("raiseShuffle")}

    var bar = header.CreateWidget<{UI}IContainer>("HeaderBar");
    bar.SetStyle({os_text("favourites-header")});
    var heading = bar.CreateWidget<{UI}IExpression>("HeaderTitle");
    heading.SetValue({os_text("Favourites")});
    {require_resolved("heading.Value", "HeaderTitle")}
    var shuffleButton = bar.CreateWidget<{UI}IButton>("ShuffleButton");
    foreach (var spare in shuffleButton.Widgets.ToList()) spare.Delete();
    var shuffleLabel = shuffleButton.CreateWidget<{UI}IExpression>("ShuffleLabel");
    shuffleLabel.SetValue({os_text("Shuffle")});
    {require_resolved("shuffleLabel.Value", "ShuffleLabel")}
    shuffleButton.OnClick.Destination = raiseShuffle;

    var pick = flow.CreateBlock("HeaderTrackCard");
    var pickTitle = pick.CreateInputParameter("Title");
    pickTitle.DataType = eSpace.TextType;
    var pickPlay = pick.CreateEvent("PlayRequested");
    var pickFrame = pick.CreateWidget<{UI}IContainer>("CardFrame");
    pickFrame.SetStyle({os_text("track-card")});
    var pickName = pickFrame.CreateWidget<{UI}IExpression>("TrackTitle");
    pickName.SetValue("Title");
    {require_resolved("pickName.Value", "TrackTitle")}
    var pickButton = pickFrame.CreateWidget<{UI}IButton>("PlayButton");
    foreach (var spare in pickButton.Widgets.ToList()) spare.Delete();
    var pickLabel = pickButton.CreateWidget<{UI}IExpression>("PlayLabel");
    pickLabel.SetValue({os_text("Play")});
    {require_resolved("pickLabel.Value", "PlayLabel")}
    pickButton.OnClick.Destination = pickPlay;
}}"""


def screen_stage(size="Wide"):
    return f"""eSpace => {{
    {find("blocksFlow", "eSpace.MobileFlows", "Components", "UI flow")}
    {find("header", f"blocksFlow.Nodes.OfType<{BLOCK}>()", "FavouritesHeader", "block")}
    {find("shuffleRequested", "header.Events", "ShuffleRequested", "block event")}
    {find("pick", f"blocksFlow.Nodes.OfType<{BLOCK}>()", "HeaderTrackCard", "block")}
    {find("screenFlow", "eSpace.MobileFlows", "MainFlow", "UI flow")}
    {find("screen", f"screenFlow.Nodes.OfType<{SCREEN}>()", "Favourites", "screen")}
    {find("top", f"screen.GetAllDescendantsOfType<{UI}IContainer>()", "FavouritesTop", "container")}
    {find("startShuffle", "screen.ScreenActions", "StartShuffle", "screen action")}
    {find("startPreview", "screen.ScreenActions", "StartPreview", "screen action")}
    if (startShuffle.InputParameters.Any()) throw new Exception("StartShuffle must take no inputs");

    var shown = top.CreateWidget<{INSTANCE}>("PageHeader");
    if (shown.Name != "PageHeader") throw new Exception("PageHeader is taken on the screen: got " + shown.Name);
    shown.SourceBlock = header;
    shown.SetArgumentValue(header.InputParameters.Single(input => input.Name == "HeaderSize"), {os_text(size)});
    shown.EventHandlers.Single(link => link.Event == shuffleRequested).Handler = startShuffle;

    var lastPlayed = top.CreateWidget<{INSTANCE}>("LastPlayedCard");
    if (lastPlayed.Name != "LastPlayedCard") throw new Exception("LastPlayedCard is taken on the screen: got " + lastPlayed.Name);
    lastPlayed.SourceBlock = pick;
    lastPlayed.SetArgumentValue(pick.InputParameters.Single(input => input.Name == "Title"), {os_text("Copper Moon")});
    lastPlayed.EventHandlers.Single(link => link.Event.Name == "PlayRequested").Handler = startPreview;
}}"""


def patch():
    return combine(header_stage(), screen_stage())


if __name__ == "__main__":
    code = patch()
    problems = lint(code)
    if problems:
        sys.exit("\n".join(problems))
    sys.stdout.buffer.write(code.encode("utf-8"))
