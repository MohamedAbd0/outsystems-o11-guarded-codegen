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
    require_name(var, name)       C# check: a new element got the name you asked for
    replace_once(target, old, new, what)  C# swap or removal of one whole CSS rule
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
import argparse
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


def require_name(var, name):
    """C# check to place right after creating an element on something that already existed: throw if the name was taken.

    Creating a taken name does not fail by itself: the model hands back PlayButton2.
    """
    return (f"if ({_variable(var)}.Name != {cs(name)}) throw new Exception("
            f"{cs(f'{name} is already taken: got ')} + {var}.Name);")


def replace_once(target, old, new, what):
    """C# statements that swap one whole rule, or whole declarations, that occur exactly once in a style sheet.

    `old` must be whole: `.badge{display: none}` is refused where the sheet says
    `.card .badge{display: none}`, because removing it would leave `.card` to join the next rule.
    Throws when it is missing (already patched or edited by hand) or not unique. It is
    replace_each with one swap. Write a theme's style sheet once per lambda: see append_once.
    """
    return replace_each(target, [(old, new, 1)], what, whole_sheet=True)


def theme_editor_end(sheet):
    """Where the part Studio generates from the Theme Editor ends; 0 when there is none.

    It ends with the first rule after the last mark: a real theme held seven equal copies.
    """
    at = sheet.rfind(THEME_EDITOR_MARK)
    return 0 if at < 0 else sheet.find("}", at) + 1


def _places(css, old):
    """Positions of `old` where it is whole rules or declarations, so `color: #fff` skips `background-color: #fff`.

    Comments count as blanks, so a commented-out rule is never a place.
    """
    css = re.sub(r"/\*.*?(?:\*/|\Z)", lambda comment: " " * len(comment[0]), css, flags=re.S)
    found, at = [], 0
    for piece in css.split(old)[:-1]:
        at += len(piece)
        before, after = css[:at].rstrip(), css[at + len(old):].lstrip()
        if (not before or before[-1] in "{};" or old[0] in "{};") and (not after or after[0] in ";}" or old[-1] in ";}"):
            found.append(at)
        at += len(old)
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


def _joins(old, new):
    """Whether putting `new` where `old` stood would leave a rule or declaration open, or join it to its neighbour."""
    def depths(css):
        depth, lowest = 0, 0
        for char in re.sub(r"\"(?:[^\"\\]|\\.)*\"|'(?:[^'\\]|\\.)*'", "", css, flags=re.S):
            depth += {"{": 1, "}": -1}.get(char, 0)
            lowest = min(lowest, depth)
        return depth, lowest
    old, new = old.strip(), new.strip()
    return (old[0] in "{}" or depths(old) != depths(new) or depths(old)[1] < 0
            or bool(new) and (old[-1] in ";}" and new[-1] not in ";}" or old[0] == ";" and new[0] != ";")
            or not new and len(old) > 1 and old[0] == old[-1] == ";")


def _checked_swaps(swaps, append):
    """The swaps and the appended text with \\n line ends; ValueError when they are ambiguous."""
    swaps = [(old.replace("\r", ""), new.replace("\r", ""), count) for old, new, count in swaps]
    append = append.strip().replace("\r", "")
    if not swaps:
        raise ValueError("swaps must not be empty")
    if append and len(append) < 3:
        raise ValueError("the text to add needs at least 3 characters")
    for index, (old, new, count) in enumerate(swaps):
        if not old.strip() or "/*" in old:
            raise ValueError("the text to swap must be CSS with no comment in it, and not empty")
        if _joins(old, new):
            raise ValueError(f"swapping {old!r} for {new!r} would join or leave open what is next to it: "
                             "give whole rules or declarations, with the same {, } and ; at the ends of both")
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
    start = theme_editor_end(sheet)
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
    `color: #fff`, one named by its selector, such as `.track-card{color: #fff`, or a whole
    rule. Every count must match exactly, or it throws before it writes. `append` is added at
    the end as in append_once, for the variables the swaps use.

    Only the CSS after the part Studio generates from the Theme Editor is changed, and that
    part must be there; `whole_sheet=True` is for a block, a screen, or a theme without it.
    Comments are left alone. The changed part is written with \\n line ends, because a real
    theme mixed both kinds.

    Do not put it in a lambda with another edit of the same sheet: see append_once.
    """
    if not isinstance(target, str) or not _LVALUE.fullmatch(target):
        raise ValueError("target must be a dotted C# lvalue such as theme.StyleSheet")
    swaps, append = _checked_swaps(swaps, append)
    data = ", ".join(f"({cs(old)}, {cs(new)}, {count})" for old, new, count in swaps)
    generated = "" if whole_sheet else (
        f"    if (eFrom == 0) throw new Exception({cs('No Theme Editor part in the style sheet: ' + what)});\n")
    added = "" if not append else (
        f"    var eNew = {cs(append)};\n"
        + _refuse_present("e", what) +
        "    eRest = eRest.TrimEnd() + \"\\n\" + eNew + \"\\n\";\n")
    return f"""{{
    var eText = {target} ?? "";
    var eFrom = eText.LastIndexOf({cs(THEME_EDITOR_MARK)}, StringComparison.Ordinal);
    eFrom = eFrom < 0 ? 0 : eText.IndexOf("}}", eFrom, StringComparison.Ordinal) + 1;
{generated}    var eRest = eText.Substring(eFrom).Replace("\\r", "");
    foreach (var (eOld, eNext, eCount) in new[] {{ {data} }})
    {{
        // The same text with its comments blanked out, so every position stays the same.
        var eKeep = new List<char>();
        var eInside = false;
        var eLast = ' ';
        foreach (var eChar in eRest)
        {{
            var eOpens = !eInside && eLast == '/' && eChar == '*';
            var eCloses = eInside && eLast == '*' && eChar == '/';
            if (eOpens) eKeep[eKeep.Count - 1] = ' ';
            eKeep.Add(eInside || eOpens ? ' ' : eChar);
            eInside = eOpens || (eInside && !eCloses);
            eLast = eOpens || eCloses ? ' ' : eChar;
        }}
        var eCss = string.Join("", eKeep);
        var ePieces = eCss.Split(new[] {{ eOld }}, StringSplitOptions.None);
        var eLeft = ePieces.Length;
        var eAt = 0;
        var eDone = 0;
        var eSeen = 0;
        var eOut = "";
        foreach (var ePiece in ePieces)
        {{
            eAt += ePiece.Length;
            eLeft--;
            if (eLeft == 0) break;
            var eBefore = eCss.Substring(0, eAt).TrimEnd();
            var eAfter = eCss.Substring(eAt + eOld.Length).TrimStart();
            if ((eBefore.Length == 0 || "{{}};".IndexOf(eBefore[eBefore.Length - 1]) >= 0 || "{{}};".IndexOf(eOld[0]) >= 0)
                && (eAfter.Length == 0 || ";}}".IndexOf(eAfter[0]) >= 0 || ";}}".IndexOf(eOld[eOld.Length - 1]) >= 0))
            {{
                eOut += eRest.Substring(eDone, eAt - eDone) + eNext;
                eDone = eAt + eOld.Length;
                eSeen++;
            }}
            eAt += eOld.Length;
        }}
        if (eSeen != eCount)
            throw new Exception("Expected " + eCount + " of '" + eOld + "' (" + {cs(what)} + "), found " + eSeen);
        eRest = eOut + eRest.Substring(eDone);
    }}
{added}    {target} = eText.Substring(0, eFrom) + eRest;
}}"""


def append_once(target, text, what):
    """C# statements that add `text` (a CSS rule, say) to the end of a text property, once.

    `target` is a C# lvalue such as `theme.StyleSheet`. Throws when the text is already
    there, so a second run refuses instead of adding it twice. "There" is plain text: a comment
    or a longer selector that holds the same text counts too. The comparison ignores line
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
    node = NODES + "IActionNode"
    return f"""{{
    var lNodes = {action}.Nodes.OfType<{node}>().ToList();
    // Where each node leads. lKind 0: straight on. 1: a column of its own. 2: the body of a For Each.
    var lNext = new Dictionary<{node}, List<({node} lTo, int lKind)>>();
    foreach (var lNode in lNodes) {{
        var lOut = new List<({node} lTo, int lKind)>();
        if (lNode is {NODES}IForEachNode lEach) {{
            if (lEach.CycleTarget != null) lOut.Add((lEach.CycleTarget, 2));
            if (lEach.Target != null) lOut.Add((lEach.Target, 0));
        }} else if (lNode is {NODES}IIfNode lIf) {{
            if (lIf.TrueTarget != null) lOut.Add((lIf.TrueTarget, 0));
            if (lIf.FalseTarget != null) lOut.Add((lIf.FalseTarget, 1));
        }} else if (lNode is {NODES}ISwitchNode lSwitch) {{
            if (lSwitch.OtherwiseTarget != null) lOut.Add((lSwitch.OtherwiseTarget, 0));
            foreach (var lCase in lSwitch.Conditions) if (lCase.Target != null) lOut.Add((lCase.Target, 1));
        }} else {{
            foreach (var lEdge in lNode.Connectors) if (lEdge.Target != null) lOut.Add((lEdge.Target, lOut.Count == 0 ? 0 : 1));
        }}
        lNext[lNode] = lOut;
    }}
    var lCol = new Dictionary<{node}, int>();
    var lRow = new Dictionary<{node}, int>();
    var lMark = new Dictionary<{node}, int>();
    var lTried = new Dictionary<{node}, int>();
    var lOrder = new List<{node}>();
    var lBack = new HashSet<({node}, {node})>();
    var lStart = lNodes.OfType<{NODES}IStartNode>().Single();
    var lRoots = new List<{node}>();
    lRoots.Add(lStart);
    lRoots.AddRange(lNodes.OfType<{NODES}IExceptionHandlerNode>());
    // The sandbox has no while loop and no recursion: one step per link and two per node is the most a walk can take.
    var lSteps = lNodes.SelectMany(lNode => lNext[lNode].Select(lLink => 0).Concat(new[] {{ 0, 0 }})).ToList();
    foreach (var lRoot in lRoots) {{
        if (lCol.ContainsKey(lRoot)) continue;
        lCol[lRoot] = lCol.Count == 0 ? 0 : lCol.Values.Max() + 2;
        lRow[lRoot] = 0;
        lTried[lRoot] = 0;
        lOrder.Add(lRoot);
        lMark[lRoot] = lOrder.Count;
        var lStack = new List<{node}>();
        lStack.Add(lRoot);
        foreach (var lStep in lSteps) {{
            if (lStack.Count == 0) break;
            var lHere = lStack[lStack.Count - 1];
            if (lTried[lHere] == lNext[lHere].Count) {{
                lStack.RemoveAt(lStack.Count - 1);
                continue;
            }}
            var lLink = lNext[lHere][lTried[lHere]];
            lTried[lHere] = lTried[lHere] + 1;
            if (lCol.ContainsKey(lLink.lTo)) {{
                if (lStack.Contains(lLink.lTo)) lBack.Add((lHere, lLink.lTo));
                continue;
            }}
            var lRight = lCol[lHere];
            if (lLink.lKind == 1) foreach (var lSeen in lOrder.Skip(lMark[lHere])) lRight = Math.Max(lRight, lCol[lSeen]);
            lCol[lLink.lTo] = lLink.lKind == 0 ? lRight : lRight + 1;
            lRow[lLink.lTo] = 0;
            lTried[lLink.lTo] = 0;
            lOrder.Add(lLink.lTo);
            lMark[lLink.lTo] = lOrder.Count;
            lStack.Add(lLink.lTo);
        }}
    }}
    // The body of each For Each, without what also follows the loop: a body may jump out of it.
    var lBody = new Dictionary<{node}, List<{node}>>();
    foreach (var lLoop in lOrder.OfType<{NODES}IForEachNode>()) {{
        var lAfter = new HashSet<{node}>();
        if (lLoop.Target != null) lAfter.Add(lLoop.Target);
        foreach (var lPass in lOrder) {{
            var lKnown = lAfter.Count;
            foreach (var lHere in lOrder) if (lAfter.Contains(lHere))
                foreach (var lLink in lNext[lHere]) if (!lBack.Contains((lHere, lLink.lTo))) lAfter.Add(lLink.lTo);
            if (lAfter.Count == lKnown) break;
        }}
        lBody[lLoop] = lLoop.NodesWithinCycle.Where(lInner => lRow.ContainsKey(lInner) && !lAfter.Contains(lInner)).ToList();
    }}
    // Push every node below all that lead to it, until nothing moves. Loop-backs do not count.
    foreach (var lPass in lOrder) {{
        var lMoved = false;
        foreach (var lHere in lOrder) foreach (var lLink in lNext[lHere]) {{
            if (lBack.Contains((lHere, lLink.lTo))) continue;
            var lLeast = lLink.lKind == 2 ? lRow[lHere] : lRow[lHere] + 1;
            if (lLink.lKind == 0 && lBody.ContainsKey(lHere))
                foreach (var lInner in lBody[lHere]) lLeast = Math.Max(lLeast, lRow[lInner] + 1);
            if (lRow[lLink.lTo] >= lLeast) continue;
            lRow[lLink.lTo] = lLeast;
            lMoved = true;
        }}
        if (!lMoved) break;
    }}
    var lTaken = new HashSet<string>();
    foreach (var lPlaced in lOrder.OrderBy(lItem => lRow[lItem]).ThenBy(lItem => lCol[lItem]).ToList())
        foreach (var lTry in lOrder) {{
            if (lTaken.Add(lCol[lPlaced] + ":" + lRow[lPlaced])) break;
            lCol[lPlaced] = lCol[lPlaced] + 1;
        }}
    var lLeft = lStart.HorizontalPosition;
    var lTop = lStart.VerticalPosition;
    foreach (var lPlaced in lOrder) {{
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


# Everything that is not code: comments, then strings of every kind, then a character.
_HOLE = r'\{(?:[^{}"]|"(?:[^"\\\n]|\\.)*")*\}'  # the {...} of an interpolated string, which is code
_NOT_CODE = re.compile(r"""//[^\n]*|/\*.*?(?:\*/|\Z)|\$"(?:[^"\\{\n]|\\.|\{\{|""" + _HOLE + r""")*"|\$?@\$?"(?:[^"]|"")*"|\$?"(?:[^"\\\n]|\\.)*"|'(?:[^'\\\n]|\\[^\n])[^'\n]*'""", re.S)
_VALUES = re.compile(r"Create\w*(?:Parameter|Variable|Attribute)")
_UNNAMED = {"CreateInputParameter", "CreateOutputParameter", "CreateLocalVariable", "CreateWidget", "CreateBlock",
            "CreateScreen", "CreateScreenAction", "CreateClientAction"}
_NAMED = re.compile(r"Create\w*(?:Parameter|Variable|Attribute|Widget|Placeholder|Block|Screen|Flow|Action|Event|Node|Aggregate|"
                    r"Structure|Entity|Role|Timer|Theme|Script|Exception)")
_CREATED = re.compile(r'([\w)\]])\.(Create\w+)(?:<[^<>]*>)?\(("\d+"|[A-Za-z_]\w*(?=[,)]))?(\)?)')
_RENAMED = re.compile(r'\.Name="(\d+)"')
# What these create has names of its own: nothing inside a new block can clash with the rest of the module.
_SCOPES = re.compile(r"Create(?:\w*(?:Block|Screen|Flow|Action|Structure|Entity)|Sibling)")
# An input or variable may be called after the plain thing it carries; a widget or action may not.
_PLAIN_VALUES = {"Label", "Text", "Value", "Icon", "Image", "Link", "List", "Item"}
_GENERIC = re.compile(
    r"(?:New)?(?:Container|Expression|Text|Button|Link|List|ListItem|Item|If|Input|Label|Icon|Image|Block|WebBlock|"
    r"Screen|Action|ClientAction|ScreenAction|ServerAction|ServiceAction|Variable|Var|Parameter|Param|Event|Node|Assign|Widget|"
    r"Placeholder|Structure|Entity|Table|Attribute|Aggregate|Role|Temp|Tmp|Test|Foo|Bar|Data|Value|Thing|Stuff)\d*")
_NODES = re.compile(r"(?:(?<![\w.])(\w+)|[\w)\]])\.CreateNode<([^<>]*)>\([^()]*\)(\.Label=)?")
_CUSTOM_CODE = ((r"(?i:Create\w*<[^<>]*javascript|\.(?:Set)?\w*javascript\w*(?:\+?=(?!=)|\())", "JavaScript"),
                (r"Create\w*<[^<>]*IAdvancedHtml", "an Advanced HTML widget"), (r"\.CreateScript\(", "a Script"))
_BANNED = ((r"(?<![\w.])eSpace\.Save\(", "eSpace.Save(", "the host saves; the lambda must not"),
           (r"(?<![\w.])Console\.", "Console.", "the sandbox rejects Console"),
           (r"(?<![\w.])System\.", "System.", "the sandbox rejects System.-qualified names; "
                                              "write .NET types with no namespace, e.g. Dictionary, StringComparison"))
# What Studio's check rejects from MCP contract 6 on. Found by shape, not by compiling: Studio has the last word.
_STATEMENTS = re.compile(r"(?<![\w.@])(?:for|while|do|try|using|lock|goto|unsafe|fixed|stackalloc|yield|await|dynamic)\b")
_STORED = re.compile(r"(?<![\w.])(?:Action|Func|Predicate|Comparison)<|(?<=[^=!<>]=)(?:\([^()]*\)|\w+)=>")
_BARE_CALL = re.compile(r"(new )?(?<![\w.])([A-Za-z_]\w*)(?:<[\w.,\[\]?<> ]*>)?\(")
_STATIC_CALL = re.compile(r"(?<![\w.])([A-Z]\w*|string|int|long|decimal|double|bool|char|object)\.(\w+)(?:<[^<>()]*>)?\(")
_KEYWORDS = {"if", "foreach", "switch", "typeof", "return", "in", "is", "and", "or", "not", "when", "var", "out", "ref", "new",
             "where", "select", "orderby", "by", "on", "let", "case", "throw", "else", "default", "for", "while", "catch", "using", "lock", "fixed", "await"}
_STATIC_ALLOWED = {"string.Join", "string.IsNullOrEmpty", "String.Join", "String.IsNullOrEmpty", "Math.Min", "Math.Max",
                   "Enumerable.Empty", "ExpressionDefinition.Parse"}
_OTHER_SHAPES = ((r"\bnew\{", "an anonymous type"), (r"\bnew [\w.<>,]+\[(?!0?\])", "an array with a size"),
                 (r"\.(?:Aggregate|GetInterfaces|GetMethods?|GetProperty|GetProperties|GetMembers?)\(", "Aggregate() or reflection"))


def _squeezed(lambda_code):
    """The code with comments gone, each string as its number ("0", "1"), and no blank that C# does not need."""
    texts = []

    def number(found):
        if found[0].startswith(("//", "/*")):
            return " "
        if found[0] not in texts:
            texts.append(found[0])
        holes = re.findall(r"\{\{|" + _HOLE, found[0]) if found[0].startswith("$") else []
        return f'"{texts.index(found[0])}"' + "".join(f"+({_NOT_CODE.sub(number, hole[1:-1])})" for hole in holes if hole != "{{")
    code = " ".join(_NOT_CODE.sub(number, lambda_code).split())
    return re.sub(r" ?([^\w ]) ?", r"\1", code), texts


def _stages(code):
    """The stages of a combine()d lambda, whose body is nothing but { } blocks; otherwise the code itself.

    Each stage is its own C# scope and may reuse another's variable names, so the rules that
    go by variable name are checked one stage at a time.
    """
    inner = re.sub(r'throw new Exception\("\d+"\);$', "", code[code.index("{") + 1:-1]) if code.startswith(("eSpace=>{", "{{")) else code
    stages, depth, start = [], 0, 0
    for at, char in enumerate(inner):
        if char == "{":
            if depth == 0:
                start = at
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                part = inner[start:at + 1]
                stages += _stages(part) if part.startswith("{{") else [part]
        elif depth == 0:
            return [code]
    return stages or [code]


def _returns_early(code):
    """True when a `return;` sits in the lambda's own body, not inside a nested lambda."""
    nested = []  # one flag per open brace: does it open a nested lambda body?
    for token in re.finditer(r"=>\{|[{}]|\breturn;", code[code.find("{") + 1:]):
        text = token.group()
        if text == "}":
            if nested:
                nested.pop()
        elif text == "return;":
            if not any(nested):
                return True
        else:
            nested.append(text != "{")
    return False


def _enclosed(code, at):
    """The code from `at` up to the bracket that closes what surrounds it."""
    depth = 0
    for end in range(at, len(code)):
        depth += {"(": 1, ")": -1}.get(code[end], 0)
        if depth < 0:
            return code[at:end]
    return code[at:]


def _meaning(expression, stage, at, depth=6):
    """`expression` with the variables set before position `at` written out, so two names for one thing compare equal."""
    if not depth:
        return expression

    def value(found):
        sets = [(one.start(), one[1]) for one in re.finditer(rf"(?<![\w.]){found[0]}=(?![=>])([^;]*);", stage[:at])]
        sets += [(one.start(), _enclosed(stage, one.end())) for one in re.finditer(rf"\bforeach\([\w.<>]+ {found[0]} in\b", stage[:at])]
        if not sets:
            return found[0]
        start, source = max(sets)
        return _meaning(source, stage, start, depth - 1)
    text = re.sub(r'(?<![\w."])[A-Za-z_]\w*', value, expression)
    for parameter in set(re.findall(r"(\w+)=>", text)):
        text = re.sub(rf"\b{parameter}\b", "_", text)
    return text


def _assigned(stage, at):
    """The variable that the statement around position `at` sets, or None."""
    found = re.search(r"(?<![\w.])(\w+)=(?![=>])", re.split(r"[;{}]", stage[:at])[-1])
    return found and found[1]


def _contract_6(code):
    """What in squeezed code the check of MCP contract 6 rejects, as short names."""
    found = [f"'{word}'" for word in _STATEMENTS.findall(code)]
    if _STORED.search(code):
        found.append("a lambda kept in a variable")
    found += [f"{call[2]}() called on its own (a local function, a stored lambda or nameof)" for call in _BARE_CALL.finditer(code)
              if not call[1] and call[2] not in _KEYWORDS | {"Action", "Func"}]
    found += [f"{owner}.{method}()" for owner, method in _STATIC_CALL.findall(code)
              if f"{owner}.{method}" not in _STATIC_ALLOWED and owner not in ("Console", "System")]
    found += [what for shape, what in _OTHER_SHAPES if re.search(shape, code)]
    return list(dict.fromkeys(found))


def _refusals(stage):
    """(position, condition) of every `if` that throws."""
    tests = ((test.start(), _enclosed(stage, test.end())) for test in re.finditer(r"\bif\(", stage))
    return [(at, test) for at, test in tests if re.match(r"\)\{?throw\b", stage[at + 3 + len(test):])]


def _name_problems(stage, texts):
    """Names that say nothing, and names nobody checked are free, in one stage."""
    problems = []
    refusals = _refusals(stage)
    # Conditions that throw when something exists, with the variables in them written out.
    exists = [(at, test) for at, test in ((at, _meaning(test, stage, at)) for at, test in refusals)
              if re.search(r"\.Any\(|!=null|>0", test) and not re.search(r"!(?!=)|==null|==0", test)]
    own = set()  # variables that hold something this stage created in a scope of its own
    for created in _CREATED.finditer(stage):
        method, argument, closed = created[2], created[3], created[4]
        owner = re.search(r"(?:^|[^\w.)\]])([A-Za-z_]\w*)(?:\.\w+)*$", stage[:created.start() + 1])
        target = _assigned(stage, created.start())
        inside = bool(owner) and owner[1] in own
        if target:
            own.discard(target)
            # `card = find ?? create` and `if (card == null) card = create` may hold an old element.
            others = [one for one in re.findall(rf"(?<![\w.]){target}=(?![=>])([^;]*);", stage[:created.start()]) if ".Create" not in one]
            if (inside or _SCOPES.fullmatch(method)) and not others and "?" not in re.split(r"[;{}]", stage[:created.start()])[-1]:
                own.add(target)
        if argument is None:
            if closed and method in _UNNAMED:
                problems.append(f"{method} without a name: name every created element after what it is for.")
            continue
        literal = re.fullmatch(r'"(\d+)"', _meaning(argument, stage, created.start()))
        if not literal or not _NAMED.fullmatch(method):
            continue
        name = texts[int(literal[1])]
        wrong = _bad_name(name, _VALUES.fullmatch(method))
        if wrong:
            problems.append(wrong)
            continue
        free = any(at < created.start() and f".Name=={literal[0]}" in test for at, test in exists)
        tested = target and any(at > created.start() and re.search(
            rf"(?<![\w.]){target}\.Name!=(?:{literal[0]}|{re.escape(argument)})(?!\w)|(?:{literal[0]}|(?<![\w.]){re.escape(argument)})!={target}\.Name\b", test)
            for at, test in refusals)
        if not re.search(r"\bI(?:If|Assign)Node>", created[0]) and not inside and not free and not tested:
            problems.append(f"Nothing checks that the name {name} is free. A taken name does not fail: the model adds {name[1:-1]}2, "
                            "so a second run would duplicate it. Put require_name(variable, name) right after it.")
    for renamed in _RENAMED.finditer(stage):
        wrong = _bad_name(texts[int(renamed[1])], False)
        if wrong:
            problems.append(wrong)
    return problems


def _bad_name(literal, is_value):
    try:
        name = json.loads(literal)
    except ValueError:
        return f"Name {literal}: write the name as a plain literal, with no escapes."
    if not re.fullmatch(r"[A-Z][A-Za-z0-9]*", name) or len(name) > 40:
        return f"Name {name!r}: use a short PascalCase name."
    if _GENERIC.fullmatch(name) and not (is_value and name in _PLAIN_VALUES):
        return f"Name {name!r} says what the element is, not what it is for."
    return None


def lint(lambda_code, allow_custom_code=False, keep_layout=(), allow_inline_style=False):
    """Problems in an emitted lambda, as a list of sentences. An empty list means clean.

    Checks the host contract (envelope, no Save, no early return, no Console or
    System.-qualified names, nothing MCP contract 6 rejects) and the house rules: every created
    element has a short name that says what it is for, and (nodes apart) a check that the name was
    free unless it sits in something the same stage created; no JavaScript or custom HTML unless nothing native
    does the job (`allow_custom_code=True`, within the limits of house rule 1); every action that
    gets nodes is arranged with layout(); every If and Assign node has a Label; no style sheet is
    written twice. `keep_layout` names the C# variables of actions someone arranged by hand and the
    user asked not to rearrange.

    Two more checks follow OutSystems' Code Quality patterns: no inline style, and no
    GetUserId() passed as an argument. The page names a style set as an extended property;
    counting `CustomStyle` too is this skill's reading of house rule 1. `allow_inline_style=True`
    lifts the style check alone, for a value that depends on row data.

    It reads text, it does not compile. Clean means none of these shapes was found, not that the
    lambda is right: it follows `var b = a;`, but not a name built at run time, one name used twice
    inside something new, or one theme reached by a cast or by two different lookups.
    """
    problems = []
    if not lambda_code.startswith(HEAD) or not lambda_code.endswith("}"):
        problems.append("The code must start with 'eSpace => {' and end with '}' with nothing after it.")
    code, texts = _squeezed(lambda_code)
    stages = _stages(code)
    for pattern, banned, why in _BANNED:
        if re.search(pattern, code):
            problems.append(f"Remove {banned} ({why}).")
    rejected = _contract_6(code)
    if rejected:
        problems.append(f"MCP contract 6 rejects {', '.join(rejected)}. Walk with foreach and break, keep a List as the stack "
                        "instead of recursion, pass lambdas only as arguments, and call only members of an object, "
                        "string.Join, string.IsNullOrEmpty, Math.Min or Math.Max.")
    if _returns_early(code):
        problems.append("Remove the early return: it skips the host's save and every later stage. Throw, or wrap the edits in an if.")
    for stage in stages:
        problems += _name_problems(stage, texts)
    if not allow_custom_code:
        for marker, what in _CUSTOM_CODE:
            if re.search(marker, code):
                problems.append(f"The lambda adds {what}. Use native widgets and actions; custom code is the last resort, for what nothing native does (house rule 1).")
    styled = any(texts[int(text)].lower().strip("$@") == '"style"' for text in re.findall(r'\.Property="(\d+)"', code))
    if not allow_inline_style and (styled or re.search(r"\.CustomStyle\+?=(?!=|null\b)", code)):
        problems.append("The lambda sets an inline style (CustomStyle, or an extended property named style). "
                        "Put the rule in a class in the theme. A value that depends on row data has no class "
                        "route: it needs the user's explicit approval.")
    # ponytail: no opt-out. A call node inside a server action may pass GetUserId(); building server
    # actions is outside this skill. Add an exception when a generator needs one.
    if any("GetUserId(" in texts[int(text)] for stage in stages for sent in re.finditer(r"SetArgumentValue\(([^;]*)", stage)
           for text in re.findall(r'"(\d+)"', _meaning(sent[1], stage, sent.start()))):
        problems.append("GetUserId() is passed as an argument. A value filled on the client can be changed by the user: "
                        "let the server action read the identity itself. (lint cannot tell a call node in a server "
                        "action, where this is safe, from one on the client.)")
    if re.search(r"\.StyleSheet\+=", code):
        problems.append("A style sheet is added to in place (+=), which nothing guards against a second run. Use append_once().")
    written = set()
    for stage in stages:
        for write in re.finditer(r"(?<![\w.])([A-Za-z_]\w*(?:\.\w+)*)\.StyleSheet=(?!=)", stage):
            sheet = _meaning(write[1], stage, write.start())
            if sheet in written:
                problems.append(f"{write[1]}.StyleSheet is written more than once. A theme's style sheet does not read back inside "
                                "the lambda, so a later write would drop an earlier one. Build the new text once and assign once.")
            written.add(sheet)
    for stage in stages:
        owners = {node[1] for node in _NODES.finditer(stage)}
        for owner in sorted(filter(None, owners - set(re.findall(r"var lNodes=(\w+)\.Nodes", stage)) - set(keep_layout))):
            problems.append(f"Action '{owner}' gets nodes but no layout({owner!r}): its flow would be left stacked. If someone "
                            "arranged this action by hand, ask the user, then name it in keep_layout.")
        if None in owners:
            problems.append("CreateNode is called on an expression. Put the action in a variable, so its layout() can be checked.")
        for node in _NODES.finditer(stage):
            if not re.search(r"I(?:If|Assign)Node$", node[2]) or node[3]:
                continue
            name = _assigned(stage, node.start())
            if not name or not re.search(rf"(?<![\w.]){name}\.Label=(?!=)", stage):
                problems.append(f"Node '{name or node[0]}' has no Label: an If or Assign shows only its Label, "
                                "so say what it decides or sets.")
    return problems


def main(argv):
    modes = {"compile-check": compile_check, "dry-run": dry_run}
    parser = argparse.ArgumentParser(prog="lambda_kit.py", description="Check or wrap one emitted lambda.")
    parser.add_argument("mode", choices=["lint", *modes])
    parser.add_argument("file", help="the saved lambda, or - for stdin")
    approved = parser.add_argument_group("lint only, each for an exception the user approved")
    approved.add_argument("--allow-custom-code", action="store_true")
    approved.add_argument("--allow-inline-style", action="store_true")
    approved.add_argument("--keep-layout", action="append", default=[], metavar="VARIABLE")
    args = parser.parse_args(argv[1:])
    try:
        # Bytes both ways: the console's own encoding must not touch Arabic text or add a newline.
        source = (sys.stdin.buffer.read() if args.file == "-" else open(args.file, "rb").read()).decode("utf-8-sig")
        if args.mode == "lint":
            problems = lint(source, args.allow_custom_code, args.keep_layout, args.allow_inline_style)
            text = "".join(problem + "\n" for problem in problems) or "clean\n"
        else:
            problems, text = [], modes[args.mode](source)
        sys.stdout.buffer.write(text.encode("utf-8"))
        return 1 if problems else 0
    except (OSError, ValueError) as error:
        sys.stderr.write(f"{error}\n")
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv))
