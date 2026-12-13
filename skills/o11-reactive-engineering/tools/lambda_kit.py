"""Helpers for Python generators that emit O11 Model API lambdas. Python 3.9+, standard library.

Import from a generator; this module never applies, saves, merges or publishes anything.
See guides/generators.md for when to use each helper.
"""
import json
import re

HEAD = "eSpace => {"
_LVALUE = re.compile(r"[A-Za-z_]\w*(?:\.[A-Za-z_]\w*)+", re.ASCII)
# C# regular string literals cannot hold these raw; json.dumps(ensure_ascii=False) leaves them raw.
_CS_NEWLINES = {"\u0085": "\\u0085", "\u2028": "\\u2028", "\u2029": "\\u2029"}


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
    """A C# string whose content is an OutSystems Text literal, for SetValue/SetArgumentValue."""
    return cs(os_literal(value))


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


def replace_once(target, old, new, what):
    """C# statements that swap a unique text marker inside a Script/CSS property.

    `target` is a C# lvalue such as `script.JavaScript`. Fails when the marker is missing
    (already patched or edited by hand) or not unique, before anything changes. The emitted
    block declares rText/rMarker/rAt; do not declare those names in the enclosing stage.
    """
    if not isinstance(target, str) or not _LVALUE.fullmatch(target):
        raise ValueError("target must be a dotted C# lvalue such as script.JavaScript")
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
