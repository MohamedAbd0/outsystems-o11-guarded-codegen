eSpace => {
    var index = "STYLES\n";
    var texts = "TEXTS\n";
    Action<string, string, string, string> sheet = (kind, owner, based, css) => {
        var text = (css ?? "").Replace("\r", "").TrimEnd();
        index += "sheet\t" + kind + "\t" + owner + "\t" + based + "\t" + text.Length + "\n";
        texts += "@@@ " + kind + "." + owner + "\n" + text + "\n";
    };
    Action<string, string, string> inline = (kind, owner, style) => {
        index += "inline\t" + kind + "\t" + owner + "\t" + style.Replace("\r", "").Replace("\n", " ").Replace("\t", " ") + "\n";
    };
    foreach (var theme in eSpace.MobileThemes)
        sheet("theme", theme.Name, theme.BaseTheme == null ? "" : theme.BaseTheme.Name, theme.StyleSheet);
    foreach (var flow in eSpace.MobileFlows)
    {
        foreach (var block in flow.Nodes.OfType<OutSystems.Model.UI.Mobile.IMobileBlock>())
        {
            var owner = flow.Name + "." + block.Name;
            if (!string.IsNullOrWhiteSpace(block.StyleSheet)) sheet("block", owner, "", block.StyleSheet);
            foreach (var widget in block.GetAllDescendantsOfType<OutSystems.Model.UI.Mobile.Widgets.IMobileWidget>())
                if (!string.IsNullOrWhiteSpace(widget.CustomStyle)) inline("block", owner, widget.CustomStyle);
            foreach (var extra in block.GetAllDescendantsOfType<OutSystems.Model.IExtendedProperty>())
                if (extra.Property != null && extra.Property.Trim().ToLowerInvariant() == "style")
                    inline("block", owner, extra.Value == null ? "" : extra.Value.Text);
        }
        foreach (var screen in flow.Nodes.OfType<OutSystems.Model.UI.Mobile.IMobileScreen>())
        {
            var owner = flow.Name + "." + screen.Name;
            if (!string.IsNullOrWhiteSpace(screen.StyleSheet)) sheet("screen", owner, "", screen.StyleSheet);
            foreach (var widget in screen.GetAllDescendantsOfType<OutSystems.Model.UI.Mobile.Widgets.IMobileWidget>())
                if (!string.IsNullOrWhiteSpace(widget.CustomStyle)) inline("screen", owner, widget.CustomStyle);
            foreach (var extra in screen.GetAllDescendantsOfType<OutSystems.Model.IExtendedProperty>())
                if (extra.Property != null && extra.Property.Trim().ToLowerInvariant() == "style")
                    inline("screen", owner, extra.Value == null ? "" : extra.Value.Text);
        }
    }
    throw new Exception(index + texts);
}