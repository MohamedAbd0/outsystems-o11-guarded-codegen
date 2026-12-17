eSpace => {
    var sheets = new List<(string kind, string owner, string based, string css)>();
    var inline = new List<(string kind, string owner, string style)>();
    foreach (var theme in eSpace.MobileThemes)
        sheets.Add(("theme", theme.Name, theme.BaseTheme == null ? "" : theme.BaseTheme.Name, theme.StyleSheet ?? ""));
    foreach (var flow in eSpace.MobileFlows)
    {
        foreach (var block in flow.Nodes.OfType<OutSystems.Model.UI.Mobile.IMobileBlock>())
        {
            var owner = flow.Name + "." + block.Name;
            if ((block.StyleSheet ?? "").Trim() != "") sheets.Add(("block", owner, "", block.StyleSheet));
            foreach (var widget in block.GetAllDescendantsOfType<OutSystems.Model.UI.Mobile.Widgets.IMobileWidget>())
                inline.Add(("block", owner, widget.CustomStyle ?? ""));
            foreach (var extra in block.GetAllDescendantsOfType<OutSystems.Model.IExtendedProperty>())
                if (extra.Property != null && extra.Property.Trim().ToLowerInvariant() == "style")
                    inline.Add(("block", owner, extra.Value == null ? "" : extra.Value.Text ?? ""));
        }
        foreach (var screen in flow.Nodes.OfType<OutSystems.Model.UI.Mobile.IMobileScreen>())
        {
            var owner = flow.Name + "." + screen.Name;
            if ((screen.StyleSheet ?? "").Trim() != "") sheets.Add(("screen", owner, "", screen.StyleSheet));
            foreach (var widget in screen.GetAllDescendantsOfType<OutSystems.Model.UI.Mobile.Widgets.IMobileWidget>())
                inline.Add(("screen", owner, widget.CustomStyle ?? ""));
            foreach (var extra in screen.GetAllDescendantsOfType<OutSystems.Model.IExtendedProperty>())
                if (extra.Property != null && extra.Property.Trim().ToLowerInvariant() == "style")
                    inline.Add(("screen", owner, extra.Value == null ? "" : extra.Value.Text ?? ""));
        }
    }
    var index = "STYLES\n";
    var texts = "TEXTS\n";
    foreach (var sheet in sheets)
    {
        var text = sheet.css.Replace("\r", "").TrimEnd();
        index += "sheet\t" + sheet.kind + "\t" + sheet.owner + "\t" + sheet.based + "\t" + text.Length + "\n";
        texts += "@@@ " + sheet.kind + "." + sheet.owner + "\n" + text + "\n";
    }
    foreach (var found in inline)
        if (found.style.Trim() != "")
            index += "inline\t" + found.kind + "\t" + found.owner + "\t" + found.style.Replace("\r", "").Replace("\n", " ").Replace("\t", " ") + "\n";
    throw new Exception(index + texts);
}