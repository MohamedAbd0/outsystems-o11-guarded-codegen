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
    remove_client_action(name)    C# guarded delete of an unused, non-public client action
    layout(action)                C# that arranges an action's nodes as a tree (moves nodes only)
    combine(*lambdas)             several full lambdas -> one, each stage in its own scope
    lint(code)                    house rules on the emitted text; [] means clean
    compile_check(code)           variant that only compiles: runs nothing, saves nothing
    dry_run(code)                 variant that runs in memory, returns TrueChange, saves nothing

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
    TrueChange reports it. A null Type is how the model marks that.
    """
    not_set = cs("(not set)")
    return (
        f"if ({expression} == null || {expression}.Type == null)\n"
        f"    throw new Exception({cs(f'{what} did not resolve: ')} + ({expression} == null ? {not_set} : {expression}.Text));"
    )


def replace_once(target, old, new, what):
    """C# statements that swap a unique text marker inside a style sheet (or other text) property.

    `target` is a C# lvalue such as `theme.StyleSheet`. Throws when the marker is missing
    (already patched or edited by hand) or not unique.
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


def remove_client_action(name):
    """C# statements that delete one module client action, only when that is safe.

    Throws when the action is missing, public (another module may call it), a function
    (expressions may call it, which no search here can see), or still referenced anywhere
    in the module: a call node, a widget or lifecycle event that leads to it, or a block
    event handler bound to it.
    """
    events = "OutSystems.Model.UI.Mobile.Events."
    return (
        "{\n"
        f"    var dOld = eSpace.ClientActions.Where(dItem => dItem.Name == {cs(name)}).ToList();\n"
        f"    if (dOld.Count != 1) throw new Exception({cs(f'Expected exactly one client action named {name}, found ')} + dOld.Count);\n"
        f"    if (dOld[0].Public) throw new Exception({cs(f'{name} is public, so another module may call it. Not deleted.')});\n"
        f"    if (dOld[0].Function) throw new Exception({cs(f'{name} is a function, so expressions may call it. Check by hand. Not deleted.')});\n"
        f"    var dCalls = eSpace.GetAllDescendantsOfType<{NODES}IExecuteClientActionNode>().Count(dNode => dNode.Action == dOld[0])\n"
        f"        + eSpace.GetAllDescendantsOfType<{events}IBuiltinEvent>().Count(dEvent => dEvent.Destination == dOld[0])\n"
        f"        + eSpace.GetAllDescendantsOfType<{events}IUILifeCycleEvent>().Count(dEvent => dEvent.Destination == dOld[0])\n"
        "        + eSpace.GetAllDescendantsOfType<OutSystems.Model.UI.IEventHandler>().Count(dLink => dLink.Handler == dOld[0]);\n"
        f"    if (dCalls > 0) throw new Exception({cs(f'{name} is still used in ')} + dCalls + \" place(s). Not deleted.\");\n"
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
_UNNAMED = {"CreateWidget", "CreateBlock", "CreateScreen", "CreateScreenAction", "CreateClientAction",
            "CreateInputParameter", "CreateOutputParameter", "CreateLocalVariable"}
_NAMED = _UNNAMED | {"CreateEvent", "CreateNode", "CreateDataAction", "CreateServerAction", "CreateStructure"}
_GENERIC = re.compile(
    r"(?:New)?(?:Container|Expression|Text|Button|Link|List|ListItem|Item|If|Input|Label|Icon|Image|Block|WebBlock|"
    r"Screen|Action|ClientAction|ScreenAction|ServerAction|Variable|Var|Parameter|Param|Event|Node|Assign|Widget|"
    r"Placeholder|Structure|Temp|Tmp|Test|Foo|Bar|Data|Value|Thing|Stuff)\d*")
_NODE_OWNER = re.compile(r"\b(\w+)\.CreateNode<")
_LAID_OUT = re.compile(r"var lNodes = (\w+)\.Nodes")
_LABELLED = re.compile(r"var (\w+) = \w+\.CreateNode<[^<>]*I(?:If|Assign)Node>")
_CUSTOM_CODE = (("IJavaScriptNode", "a JavaScript node"), ("IAdvancedHtml", "an Advanced HTML widget"),
                ("CreateScript", "a Script"), (".JavaScript =", "JavaScript text"))


def lint(lambda_code, allow_custom_code=False):
    """Problems in an emitted lambda, as a list of sentences. An empty list means clean.

    Checks the host contract (envelope, no Save, no Console or System.-qualified names) and
    the house rules: every created element has a short name that says what it is for; no
    JavaScript or custom HTML unless the user approved it (`allow_custom_code=True`); every
    action that gets nodes is arranged with layout(); every If and Assign node has a Label.
    """
    problems = []
    if not lambda_code.startswith(HEAD) or not lambda_code.endswith("}"):
        problems.append("The code must start with 'eSpace => {' and end with '}' with nothing after it.")
    code = _STRING.sub('""', lambda_code)
    for banned, why in (("eSpace.Save(", "the host saves; the lambda must not"),
                        ("Console.", "the sandbox rejects Console"),
                        ("System.", "the sandbox rejects System.-qualified names; write the type unqualified")):
        if re.search(r"(?<![\w.])" + re.escape(banned), code):
            problems.append(f"Remove {banned} ({why}).")
    for created in _CREATED.finditer(lambda_code):
        method, literal = created.group(1), created.group(2)
        if literal is None:
            if method in _UNNAMED:
                problems.append(f"{method} without a name: name every created element after what it is for.")
            continue
        if method not in _NAMED:
            continue
        name = json.loads(literal)
        if not re.fullmatch(r"[A-Z][A-Za-z0-9]*", name) or len(name) > 40:
            problems.append(f"Name {name!r}: use a short PascalCase name.")
        elif _GENERIC.fullmatch(name):
            problems.append(f"Name {name!r} says what the element is, not what it is for.")
    if not allow_custom_code:
        for marker, what in _CUSTOM_CODE:
            if marker in code:
                problems.append(f"The lambda adds {what}. Use native widgets and actions; custom code needs the user's explicit approval.")
    for owner in sorted(set(_NODE_OWNER.findall(code)) - set(_LAID_OUT.findall(code))):
        problems.append(f"Action '{owner}' gets nodes but no layout({owner!r}): its flow would be left stacked.")
    for node in _LABELLED.findall(code):
        if not re.search(rf"\b{node}\.Label\s*=", code):
            problems.append(f"Node '{node}' has no Label: an If or Assign shows only its Label, so say what it decides or sets.")
    return problems


def main(argv):
    modes = {"compile-check": compile_check, "dry-run": dry_run}
    if len(argv) != 3 or argv[1] not in set(modes) | {"lint"}:
        sys.stderr.write("usage: lambda_kit.py {lint|compile-check|dry-run} FILE   (FILE may be - for stdin)\n")
        return 2
    try:
        source = sys.stdin.read() if argv[2] == "-" else open(argv[2], encoding="utf-8").read()
        if argv[1] == "lint":
            problems = lint(source)
            sys.stdout.write("".join(problem + "\n" for problem in problems) or "clean\n")
            return 1 if problems else 0
        sys.stdout.write(modes[argv[1]](source))
    except (OSError, ValueError) as error:
        sys.stderr.write(f"{error}\n")
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
