"""Helpers for Python generators that emit O11 Model API lambdas. Python 3.9+, standard library.

Import these from a generator (copy this file next to it, or put this folder on sys.path).
Nothing here talks to Studio: every function returns text.

    cs(value)                     C# string literal
    os_literal(value)             OutSystems Text literal (quotes doubled, line breaks as NewLine())
    os_text(value)                C# string holding an OutSystems Text literal
    choose(flag, a, b)            OutSystems If(flag, "a", "b"), e.g. for two languages
    find(var, source, name, what) C# lookup of exactly one element by name, with a clear error
    require_unset(expr, what)     C# guard: an expression is still empty
    require_resolved(expr, what)  C# check: an expression parsed and resolved after you set it
    replace_once(target, old, new, what)  C# swap of a unique marker in a style sheet
    replace_each(target, swaps, what)     C# swap of repeated CSS declarations, each with its exact count
    replaced(sheet, swaps)                the same swap in Python, on a saved style sheet
    append_once(target, text, what)       C# that adds text (a CSS rule) unless it is already there
    remove_client_action(name)    C# guarded delete of an unused, non-public client action
    layout(action)                C# that arranges an action's nodes as a tree (moves nodes only)
    combine(*lambdas)             several full lambdas -> one, each stage in its own scope
    lint(code)                    house rules on the emitted text; [] means clean
    compile_check(code)           variant that only compiles: runs nothing, saves nothing
    dry_run(code)                 variant that runs in memory, returns the validator's messages, saves nothing

Command line, for a lambda already saved to a file (FILE may be - for stdin):

    python3 lambda_kit.py lint patch.cs
    python3 lambda_kit.py compile-check patch.cs > patch.compile.cs
    python3 lambda_kit.py dry-run patch.cs > patch.dryrun.cs
"""
import json
import re
import sys

HEAD = "eSpace => {"
NODES = "OutSystems.Model.Logic.Nodes."
# A comment Studio writes into the part of a theme it generates from the Theme Editor.
THEME_EDITOR_MARK = 'To modify this CSS, click "Open Theme Editor".'
_NAME = re.compile(r"[A-Za-z_]\w*", re.ASCII)
_LVALUE = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+", re.ASCII)
# C# regular string literals cannot hold these raw; json.dumps(ensure_ascii=False) leaves them raw.
_CS_NEWLINES = {"\u0085": "\\u0085", " ": "\\u2028", " ": "\\u2029"}


def cs(value):
    """A C# string literal holding `value` exactly."""
    if not isinstance(value, str):
        raise TypeError("cs() takes a str")
    text = json.dumps(value, ensure_ascii=False)
    for raw, escaped in _CS_NEWLINES.items():
        text = text.replace(raw, escaped)
    return text


def os_literal(value):
    """An OutSystems expression Text value: quotes doubled, line breaks joined with NewLine()."""
    if not isinstance(value, str):
        raise TypeError("os_literal() takes a str")
    lines = value.replace("\r\n", "\n").replace("\r", "\n").split("\n")
    return " + NewLine() + ".join('"' + line.replace('"', '""') + '"' for line in lines)


def os_text(value):
    """A C# string whose content is an OutSystems Text literal, for SetValue/SetStyle/SetArgumentValue."""
    return cs(os_literal(value))


def choose(flag, when_true, when_false):
    """The OutSystems expression If(flag, "when_true", "when_false").

    `flag` is an OutSystems expression (code); the two values are plain text.
    Pass the result through cs() when handing it to SetValue.
    """
    if not isinstance(flag, str) or not flag.strip():
        raise ValueError("flag must be an OutSystems expression such as UseEnglish")
    return f"If({flag}, {os_literal(when_true)}, {os_literal(when_false)})"


def _variable(var):
    if not isinstance(var, str) or not _NAME.fullmatch(var):
        raise ValueError("expected a C# identifier")
    return var


def find(var, source, name, what):
    """C# statements declaring `var` as the one element of `source` whose Name is `name`.

    `source` is a C# expression yielding model objects, for example
    `block.GetAllDescendantsOfType<ServiceStudio.Plugin.NRWidgets.IButton>()`.
    Zero or several matches throw a message that names `what` and `name`, so a wrong
    name in the inputs is obvious from the response.
    """
    _variable(var)
    return (
        f"var {var}Found = {source}.Where({var}Item => {var}Item.Name == {cs(name)}).ToList();\n"
        f"if ({var}Found.Count != 1) throw new Exception("
        f"{cs(f'Expected exactly one {what} named {name}, found ')} + {var}Found.Count);\n"
        f"var {var} = {var}Found[0];"
    )


_EMPTY_TEXT = cs('""')


def require_unset(expression, what):
    """C# guard: throw unless the expression is still empty.

    `expression` is a C# expression of the model's expression type, e.g. `title.Value`.
    A widget whose value was never set has a null expression; an empty text also counts as unset.
    """
    return (
        f"if ({expression} != null && !string.IsNullOrEmpty({expression}.Text) && {expression}.Text != {_EMPTY_TEXT})\n"
        f"    throw new Exception({cs(f'{what} already has a value: ')} + {expression}.Text);"
    )


def require_resolved(expression, what):
    """C# check to place right after setting an expression: throw if it did not parse or resolve.

    Setting a broken expression does not fail by itself: it is stored as invalid and only
    the validator reports it. A null Type is how the model marks that.
    """
    not_set = cs("(not set)")
    return (
        f"if ({expression} == null || {expression}.Type == null)\n"
        f"    throw new Exception({cs(f'{what} did not resolve: ')} + ({expression} == null ? {not_set} : {expression}.Text));"
    )


def replace_once(target, old, new, what):
    """C# statements that swap a unique text marker inside a style sheet (or other text) property.

    `target` is a C# lvalue such as `theme.StyleSheet`. Throws when the marker is missing
    (already patched or edited by hand) or not unique. Write a theme's style sheet once per
    lambda: see append_once.
    """
    if not isinstance(target, str) or not _LVALUE.fullmatch(target):
        raise ValueError("target must be a dotted C# lvalue such as theme.StyleSheet")
    if not old:
        raise ValueError("the marker must not be empty")
    if old in new:
        raise ValueError("the replacement contains the marker, so a second run would not be detected")
    return (
        "{\n"
        f"    var rText = {target} ?? \"\";\n"
        f"    var rMarker = {cs(old)};\n"
        "    var rAt = rText.IndexOf(rMarker, StringComparison.Ordinal);\n"
        "    if (rAt < 0 || rText.IndexOf(rMarker, rAt + 1, StringComparison.Ordinal) >= 0)\n"
        f"        throw new Exception({cs('Marker missing or not unique: ' + what)});\n"
        f"    {target} = rText.Substring(0, rAt) + {cs(new)} + rText.Substring(rAt + rMarker.Length);\n"
        "}"
    )


def theme_editor_end(sheet):
    """Where the part Studio generates from the Theme Editor ends; 0 when there is none.

    It ends with the first rule after the last mark: a real theme held seven equal copies.
    """
    at = sheet.rfind(THEME_EDITOR_MARK)
    return 0 if at < 0 else sheet.find("}", at) + 1


def _places(css, old):
    """Positions of `old` where it is whole declarations, so `color: #fff` skips `background-color: #fff`."""
    found, at = [], css.find(old)
    while at >= 0:
        before, after = css[:at].rstrip(), css[at + len(old):].lstrip()
        whole = (not before or before[-1] in "{};/") and (not after or after[0] in ";}")
        if whole:
            found.append(at)
        at = css.find(old, at + (len(old) if whole else 1))
    return found


def _present(sheet, new):
    """Whether `new` is in the sheet, whole or without its first characters right after the Theme Editor's part.

    The vendor's notes report that Studio can drop two characters there. Nowhere else is a
    shorter text accepted, or `h1{margin: 0}` would count as present because of `.card p{margin: 0}`.
    """
    start = theme_editor_end(sheet)
    return new in sheet or (start > 0 and sheet[start:].lstrip().find(new[2:].lstrip()) in (0, 1))


def _refuse_present(var, what):
    """C# twin of _present: throws when {var}New is already in {var}Text."""
    return (
        f"    var {var}Flat = {var}Text.Replace(\"\\r\", \"\");\n"
        f"    var {var}Own = {var}Flat.LastIndexOf({cs(THEME_EDITOR_MARK)}, StringComparison.Ordinal);\n"
        f"    {var}Own = {var}Own < 0 ? 0 : {var}Flat.IndexOf(\"}}\", {var}Own, StringComparison.Ordinal) + 1;\n"
        f"    var {var}Find = {var}New.Replace(\"\\r\", \"\");\n"
        f"    var {var}Cut = {var}Own == 0 ? -1\n"
        f"        : {var}Flat.Substring({var}Own).TrimStart().IndexOf({var}Find.Substring(2).TrimStart(), StringComparison.Ordinal);\n"
        f"    if ({var}Flat.IndexOf({var}Find, StringComparison.Ordinal) >= 0 || {var}Cut == 0 || {var}Cut == 1)\n"
        f"        throw new Exception({cs('Already present: ' + what)});\n"
    )


def _checked_swaps(swaps, append):
    """The swaps and the appended text with \\n line ends; ValueError when they are ambiguous."""
    swaps = [(old.replace("\r", ""), new.replace("\r", ""), count) for old, new, count in swaps]
    append = append.strip().replace("\r", "")
    if not swaps:
        raise ValueError("swaps must not be empty")
    if append and len(append) < 3:
        raise ValueError("the text to add needs at least 3 characters")
    for index, (old, new, count) in enumerate(swaps):
        if not old.strip():
            raise ValueError("the text to swap must not be empty")
        if type(count) is not int or count < 1:
            raise ValueError(f"the count of {old!r} must be a whole number from 1")
        if any(_places(other, old) for at, (other, _, _) in enumerate(swaps) if at != index):
            raise ValueError(f"{old!r} is also inside another swap, so its count would depend on their order")
        if any(_places(other, old) for _, other, _ in swaps):
            raise ValueError(f"a replacement contains {old!r}, so a second run would not be detected")
    return swaps, append


def replaced(sheet, swaps, append="", whole_sheet=False):
    """What replace_each leaves in a style sheet whose line ends are \\n; ValueError where its C# throws.

    Compare it with the sheet you read back after the merge.
    """
    swaps, append = _checked_swaps(swaps, append)
    start = 0 if whole_sheet else theme_editor_end(sheet)
    if not whole_sheet and not start:
        raise ValueError("no Theme Editor part in the style sheet")
    rest = sheet[start:]
    for old, new, count in swaps:
        found = _places(rest, old)
        if len(found) != count:
            raise ValueError(f"expected {count} of {old!r}, found {len(found)}")
        for at in reversed(found):
            rest = rest[:at] + new + rest[at + len(old):]
    if append:
        if _present(sheet, append):
            raise ValueError("the text to add is already present")
        rest = rest.rstrip() + "\n" + append + "\n"
    return sheet[:start] + rest


def replace_each(target, swaps, what, append="", whole_sheet=False):
    """C# statements that swap repeated CSS declarations in one style sheet, in a single write.

    `swaps` is a list of (old, new, count). `old` is whole declarations, such as
    `color: #fff`, or one named by its selector, such as `.track-card{color: #fff`. Every
    count must match exactly, or it throws before it writes. `append` is added at the end as
    in append_once, for the variables the swaps use.

    Only the CSS after the part Studio generates from the Theme Editor is changed, and that
    part must be there; `whole_sheet=True` is for a block, a screen, or a theme without it.
    The changed part is written with \\n line ends, because a real theme mixed both kinds.

    Do not put it in a lambda with another edit of the same sheet: see append_once.
    """
    if not isinstance(target, str) or not _LVALUE.fullmatch(target):
        raise ValueError("target must be a dotted C# lvalue such as theme.StyleSheet")
    swaps, append = _checked_swaps(swaps, append)
    olds, news = (", ".join(cs(swap[part]) for swap in swaps) for part in (0, 1))
    start = "    var eFrom = 0;\n" if whole_sheet else (
        f"    var eFrom = eText.LastIndexOf({cs(THEME_EDITOR_MARK)}, StringComparison.Ordinal);\n"
        "    eFrom = eFrom < 0 ? 0 : eText.IndexOf(\"}\", eFrom, StringComparison.Ordinal) + 1;\n"
        f"    if (eFrom == 0) throw new Exception({cs('No Theme Editor part in the style sheet: ' + what)});\n")
    added = "" if not append else (
        f"    var eNew = {cs(append)};\n"
        + _refuse_present("e", what) +
        "    eRest = eRest.TrimEnd() + \"\\n\" + eNew + \"\\n\";\n")
    return (
        "{\n"
        f"    var eText = {target} ?? \"\";\n"
        + start +
        "    var eRest = eText.Substring(eFrom).Replace(\"\\r\", \"\");\n"
        f"    var eOlds = new[] {{ {olds} }};\n"
        f"    var eNews = new[] {{ {news} }};\n"
        f"    var eCounts = new[] {{ {', '.join(str(count) for _, _, count in swaps)} }};\n"
        "    for (var eSwap = 0; eSwap < eOlds.Length; eSwap++)\n"
        "    {\n"
        "        var eOld = eOlds[eSwap];\n"
        "        var eSeen = 0;\n"
        "        var eAt = eRest.IndexOf(eOld, StringComparison.Ordinal);\n"
        "        while (eAt >= 0)\n"
        "        {\n"
        "            var eBefore = eRest.Substring(0, eAt).TrimEnd();\n"
        "            var eAfter = eRest.Substring(eAt + eOld.Length).TrimStart();\n"
        "            var eWhole = (eBefore.Length == 0 || \"{};/\".IndexOf(eBefore[eBefore.Length - 1]) >= 0)\n"
        "                && (eAfter.Length == 0 || \";}\".IndexOf(eAfter[0]) >= 0);\n"
        "            if (eWhole)\n"
        "            {\n"
        "                eRest = eRest.Substring(0, eAt) + eNews[eSwap] + eRest.Substring(eAt + eOld.Length);\n"
        "                eSeen++;\n"
        "            }\n"
        "            eAt = eRest.IndexOf(eOld, eAt + (eWhole ? eNews[eSwap].Length : 1), StringComparison.Ordinal);\n"
        "        }\n"
        "        if (eSeen != eCounts[eSwap])\n"
        f"            throw new Exception(\"Expected \" + eCounts[eSwap] + \" of '\" + eOld + \"' (\" + {cs(what)} + \"), found \" + eSeen);\n"
        "    }\n"
        + added +
        f"    {target} = eText.Substring(0, eFrom) + eRest;\n"
        "}"
    )


def append_once(target, text, what):
    """C# statements that add `text` (a CSS rule, say) to the end of a text property, once.

    `target` is a C# lvalue such as `theme.StyleSheet`. Throws when the text is already
    there, so a second run refuses instead of adding it twice. The comparison ignores line
    endings, which a saved style sheet may not keep, and knows the text again right after the
    Theme Editor's part when it lost its first two characters there (from the vendor's notes).

    Write a theme's style sheet once per lambda. Inside the lambda that changed it, a theme
    keeps returning its old text (run on Studio), so a second append_once or replace_once
    on it would be built from text without the first. Join the rules into one `text`.
    lint() reports any style sheet written twice; it cannot tell a theme from a block.
    """
    if not isinstance(target, str) or not _LVALUE.fullmatch(target):
        raise ValueError("target must be a dotted C# lvalue such as theme.StyleSheet")
    if not isinstance(text, str) or len(text.strip().replace("\r", "")) < 3:
        raise ValueError("the text to add needs at least 3 characters")
    return (
        "{\n"
        f"    var aText = {target} ?? \"\";\n"
        f"    var aNew = {cs(text.strip())};\n"
        + _refuse_present("a", what) +
        f"    {target} = (aText.Length == 0 ? \"\" : aText.TrimEnd() + \"\\n\") + aNew + \"\\n\";\n"
        "}"
    )


def remove_client_action(name):
    """C# statements that delete one module client action, only when that is safe.

    Throws when the action is missing, public (another module may call it), a function
    (expressions may call it, which no search here can see), or still called by a node
    anywhere in the module. Call nodes are the only references to look for: the API refuses
    a module client action as a click, a lifecycle event or a block event handler.
    """
    return (
        "{\n"
        f"    var dOld = eSpace.ClientActions.Where(dItem => dItem.Name == {cs(name)}).ToList();\n"
        f"    if (dOld.Count != 1) throw new Exception({cs(f'Expected exactly one client action named {name}, found ')} + dOld.Count);\n"
        f"    if (dOld[0].Public) throw new Exception({cs(f'{name} is public, so another module may call it. Not deleted.')});\n"
        f"    if (dOld[0].Function) throw new Exception({cs(f'{name} is a function, so expressions may call it. Check by hand. Not deleted.')});\n"
        f"    var dCalls = eSpace.GetAllDescendantsOfType<{NODES}IExecuteClientActionNode>().Count(dNode => dNode.Action == dOld[0]);\n"
        f"    if (dCalls > 0) throw new Exception({cs(f'{name} is still called from ')} + dCalls + \" place(s). Not deleted.\");\n"
        "    dOld[0].Delete();\n"
        "}"
    )


def layout(action):
    """C# statements that arrange the nodes of `action` (a C# variable) as a top-down tree.

    Start stays where it is and the main path runs straight down. An If's False branch and
    each Switch condition open a column to the right of everything the branches before them
    used, so two branches never share a column. A For Each body sits to the right of its
    node and the flow continues below the body. A node where branches meet sits below the
    deepest of them. Exception handlers get columns of their own on the right.
    Only positions change: no node, connector or property is created, removed or rewired.
    Nodes that nothing leads to are left where they are.
    """
    _variable(action)
    return f"""{{
    var lNodes = {action}.Nodes.OfType<{NODES}IActionNode>().ToList();
    var lCol = new Dictionary<{NODES}IActionNode, int>();
    var lRow = new Dictionary<{NODES}IActionNode, int>();
    var lPath = new HashSet<{NODES}IActionNode>();
    var lOrder = new List<{NODES}IActionNode>();
    Action<{NODES}IActionNode, int, int> lVisit = null;
    lVisit = (lNode, lC, lR) => {{
        if (lNode == null || lPath.Contains(lNode)) return;
        if (lRow.ContainsKey(lNode) && lRow[lNode] >= lR) return;
        lRow[lNode] = lR;
        if (!lCol.ContainsKey(lNode)) {{ lCol[lNode] = lC; lOrder.Add(lNode); }}
        var lHere = lCol[lNode];
        var lMark = lOrder.Count;
        lPath.Add(lNode);
        if (lNode is {NODES}IForEachNode lEach) {{
            lVisit(lEach.CycleTarget, lHere + 1, lR);
            var lBelow = lR;
            foreach (var lInner in lEach.NodesWithinCycle)
                if (lRow.ContainsKey(lInner) && lRow[lInner] > lBelow) lBelow = lRow[lInner];
            lVisit(lEach.Target, lHere, lBelow + 1);
        }} else {{
            {NODES}IActionNode lMain = null;
            var lSides = new List<{NODES}IActionNode>();
            if (lNode is {NODES}IIfNode lIf) {{
                lMain = lIf.TrueTarget;
                lSides.Add(lIf.FalseTarget);
            }} else if (lNode is {NODES}ISwitchNode lSwitch) {{
                lMain = lSwitch.OtherwiseTarget;
                foreach (var lCase in lSwitch.Conditions) lSides.Add(lCase.Target);
            }} else {{
                foreach (var lEdge in lNode.Connectors) {{
                    if (lMain == null) lMain = lEdge.Target; else lSides.Add(lEdge.Target);
                }}
            }}
            lVisit(lMain, lHere, lR + 1);
            foreach (var lSide in lSides) {{
                var lRight = lHere;
                foreach (var lSeen in lOrder.Skip(lMark)) if (lCol[lSeen] > lRight) lRight = lCol[lSeen];
                lVisit(lSide, lRight + 1, lR + 1);
            }}
        }}
        lPath.Remove(lNode);
    }};
    var lStart = lNodes.OfType<{NODES}IStartNode>().Single();
    lVisit(lStart, 0, 0);
    foreach (var lHandler in lNodes.OfType<{NODES}IExceptionHandlerNode>())
        if (!lRow.ContainsKey(lHandler)) lVisit(lHandler, lCol.Values.Max() + 2, 0);
    var lTaken = new HashSet<string>();
    foreach (var lPlaced in lRow.Keys.OrderBy(lItem => lRow[lItem]).ThenBy(lItem => lCol[lItem]).ToList())
        while (!lTaken.Add(lCol[lPlaced] + ":" + lRow[lPlaced])) lCol[lPlaced]++;
    var lLeft = lStart.HorizontalPosition;
    var lTop = lStart.VerticalPosition;
    foreach (var lPlaced in lRow.Keys.ToList()) {{
        lPlaced.HorizontalPosition = lLeft + lCol[lPlaced] * 1800;
        lPlaced.VerticalPosition = lTop + lRow[lPlaced] * 1400;
    }}
}}"""


def body(lambda_code):
    """The statements inside one `eSpace => { ... }` lambda."""
    code = lambda_code.strip()
    if not code.startswith(HEAD) or not code.endswith("}"):
        raise ValueError("expected a full 'eSpace => { ... }' lambda")
    return code[len(HEAD):-1].strip("\n")


def combine(*lambdas):
    """One lambda that runs each stage in order, each in its own C# scope, in one applyModelApiCode call."""
    if not lambdas:
        raise ValueError("combine() needs at least one stage")
    return HEAD + "\n" + "\n".join("{\n" + body(code) + "\n}" for code in lambdas) + "\n}"


def compile_check(lambda_code):
    """The same lambda, wrapped so Studio compiles every line but runs none of it.

    Expect exceptionMessage "COMPILED". A compile error names the wrong member or type.
    """
    return HEAD + "\nif (eSpace == null) {\n" + body(lambda_code) + '\n}\nthrow new Exception("COMPILED");\n}'


def dry_run(lambda_code):
    """The same lambda with a final throw: the edits run in memory and nothing is saved.

    Expect exceptionMessage "DRYRUN"; the response's validationMessages describe the edited model.
    """
    return HEAD + "\n" + body(lambda_code) + '\nthrow new Exception("DRYRUN");\n}'


_STRING = re.compile(r'"(?:[^"\\]|\\.)*"')
_CREATED = re.compile(r'\.(Create\w+)(?:<[^<>]*>)?\(\s*("(?:[^"\\]|\\.)*")?')
_VALUES = {"CreateInputParameter", "CreateOutputParameter", "CreateLocalVariable"}
_UNNAMED = _VALUES | {"CreateWidget", "CreateBlock", "CreateScreen", "CreateScreenAction", "CreateClientAction"}
_NAMED = _UNNAMED | {"CreateEvent", "CreateNode", "CreateDataAction", "CreateServerAction", "CreateStructure"}
# An input or variable may be called after the plain thing it carries; a widget or action may not.
_PLAIN_VALUES = {"Label", "Text", "Value", "Icon", "Image", "Link", "List", "Item"}
_GENERIC = re.compile(
    r"(?:New)?(?:Container|Expression|Text|Button|Link|List|ListItem|Item|If|Input|Label|Icon|Image|Block|WebBlock|"
    r"Screen|Action|ClientAction|ScreenAction|ServerAction|Variable|Var|Parameter|Param|Event|Node|Assign|Widget|"
    r"Placeholder|Structure|Temp|Tmp|Test|Foo|Bar|Data|Value|Thing|Stuff)\d*")
_NODE_OWNER = re.compile(r"\b(\w+)\.CreateNode<")
_LAID_OUT = re.compile(r"var lNodes = (\w+)\.Nodes")
_LABELLED = re.compile(r"var (\w+) = \w+\.CreateNode<[^<>]*I(?:If|Assign)Node>")
_CUSTOM_CODE = ((r"(?i)javascript", "JavaScript"), ("IAdvancedHtml", "an Advanced HTML widget"), ("CreateScript", "a Script"))
_BANNED = ((r"(?<![\w.])eSpace\s*\.\s*Save\s*\(", "eSpace.Save(", "the host saves; the lambda must not"),
           (r"(?<![\w.])Console\s*\.", "Console.", "the sandbox rejects Console"),
           (r"(?<![\w.])System\s*\.", "System.", "the sandbox rejects System.-qualified names; "
                                                "write .NET types with no namespace, e.g. Dictionary, StringComparison"))


def _stages(code):
    """The stages of a combine()d lambda, whose body is nothing but { } blocks; otherwise the code itself.

    Each stage is its own C# scope and may reuse another's variable names, so the rules that
    go by variable name (layout, Label) are checked one stage at a time.
    """
    inner = code[len(HEAD):-1] if code.startswith(HEAD) else code
    stages, depth, start = [], 0, 0
    for at, char in enumerate(inner):
        if char == "{":
            if depth == 0:
                start = at
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                stages.append(inner[start:at + 1])
        elif depth == 0 and not char.isspace():
            return [code]
    return stages or [code]


def _returns_early(code):
    """True when a `return` sits in the lambda's own body, not inside a nested lambda."""
    nested = []  # one flag per open brace: does it open a nested lambda body?
    for token in re.finditer(r"=>\s*\{|[{}]|\breturn\b", code[len(HEAD):]):
        text = token.group()
        if text == "}":
            if nested:
                nested.pop()
        elif text == "return":
            if not any(nested):
                return True
        else:
            nested.append(text != "{")
    return False


_SHEET_WRITE = re.compile(r"(?<![\w.])([A-Za-z_]\w*(?:\.\w+)*\.StyleSheet)\s*=(?!=)")
# These two read the raw text: "style" and GetUserId() sit inside string literals.
_INLINE_STYLE = re.compile(r'\.CustomStyle\s*=(?!=)(?!\s*null\b)|\.Property\s*=\s*"(?i:style)"')
# ponytail: no opt-out. A call node inside a server action may pass GetUserId(); building server
# actions is outside this skill. Add an exception when a generator needs one.
_IDENTITY_ARGUMENT = re.compile(r"SetArgumentValue\s*\([^;]*GetUserId\s*\(")


def lint(lambda_code, allow_custom_code=False, keep_layout=(), allow_inline_style=False):
    """Problems in an emitted lambda, as a list of sentences. An empty list means clean.

    Checks the host contract (envelope, no Save, no early return, no Console or
    System.-qualified names) and the house rules: every created element has a short name
    that says what it is for; no JavaScript or custom HTML unless nothing native does the job
    (`allow_custom_code=True`, within the limits of house rule 1); every action that gets nodes is arranged with layout();
    every If and Assign node has a Label; no style sheet is written twice. `keep_layout` names the C# variables of actions
    someone arranged by hand and the user asked not to rearrange.

    Two more checks follow OutSystems' Code Quality patterns: no inline style, and no
    GetUserId() passed as an argument. The page names a style set as an extended property;
    counting `CustomStyle` too is this skill's reading of house rule 1. `allow_inline_style=True`
    lifts the style check alone, for a value that depends on row data.
    """
    problems = []
    if not lambda_code.startswith(HEAD) or not lambda_code.endswith("}"):
        problems.append("The code must start with 'eSpace => {' and end with '}' with nothing after it.")
    code = _STRING.sub('""', lambda_code)
    for pattern, banned, why in _BANNED:
        if re.search(pattern, code):
            problems.append(f"Remove {banned} ({why}).")
    if _returns_early(code):
        problems.append("Remove the early return: it skips the host's save and every later stage. Throw, or wrap the edits in an if.")
    for created in _CREATED.finditer(lambda_code):
        method, literal = created.group(1), created.group(2)
        if literal is None:
            if method in _UNNAMED:
                problems.append(f"{method} without a name: name every created element after what it is for.")
            continue
        if method not in _NAMED:
            continue
        try:
            name = json.loads(literal)
        except ValueError:
            problems.append(f"Name {literal}: write the name as a plain literal, with no escapes.")
            continue
        if not re.fullmatch(r"[A-Z][A-Za-z0-9]*", name) or len(name) > 40:
            problems.append(f"Name {name!r}: use a short PascalCase name.")
        elif _GENERIC.fullmatch(name) and not (method in _VALUES and name in _PLAIN_VALUES):
            problems.append(f"Name {name!r} says what the element is, not what it is for.")
    if not allow_custom_code:
        for marker, what in _CUSTOM_CODE:
            if re.search(marker, code):
                problems.append(f"The lambda adds {what}. Use native widgets and actions; custom code is the last resort, for what nothing native does (house rule 1).")
    if not allow_inline_style and _INLINE_STYLE.search(lambda_code):
        problems.append("The lambda sets an inline style (CustomStyle, or an extended property named style). "
                        "Put the rule in a class in the theme. A value that depends on row data has no class "
                        "route: it needs the user's explicit approval.")
    if _IDENTITY_ARGUMENT.search(lambda_code):
        problems.append("GetUserId() is passed as an argument. A value filled on the client can be changed by the user: "
                        "let the server action read the identity itself. (lint cannot tell a call node in a server "
                        "action, where this is safe, from one on the client.)")
    for target in sorted(set(_SHEET_WRITE.findall(code))):
        if len(re.findall(rf"(?<![\w.]){re.escape(target)}\s*=(?!=)", code)) > 1:
            problems.append(f"{target} is written more than once. A theme's style sheet does not read back inside "
                            "the lambda, so a later write would drop an earlier one. Build the new text once and assign once.")
    for stage in _stages(code):
        for owner in sorted(set(_NODE_OWNER.findall(stage)) - set(_LAID_OUT.findall(stage)) - set(keep_layout)):
            problems.append(f"Action '{owner}' gets nodes but no layout({owner!r}): its flow would be left stacked.")
        for node in _LABELLED.findall(stage):
            if not re.search(rf"\b{node}\.Label\s*=", stage):
                problems.append(f"Node '{node}' has no Label: an If or Assign shows only its Label, so say what it decides or sets.")
    return problems


def main(argv):
    modes = {"compile-check": compile_check, "dry-run": dry_run}
    if len(argv) != 3 or argv[1] not in set(modes) | {"lint"}:
        sys.stderr.write("usage: lambda_kit.py {lint|compile-check|dry-run} FILE   (FILE may be - for stdin)\n")
        return 2
    try:
        # Bytes both ways: the console's own encoding must not touch Arabic text or add a newline.
        source = (sys.stdin.buffer.read() if argv[2] == "-" else open(argv[2], "rb").read()).decode("utf-8-sig")
        problems = lint(source) if argv[1] == "lint" else []
        text = ("".join(problem + "\n" for problem in problems) or "clean\n") if argv[1] == "lint" else modes[argv[1]](source)
        sys.stdout.buffer.write(text.encode("utf-8"))
        return 1 if problems else 0
    except (OSError, ValueError) as error:
        sys.stderr.write(f"{error}\n")
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
