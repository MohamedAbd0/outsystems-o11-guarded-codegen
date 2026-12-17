"""Report what is not unified in the styles of an O11 module. Reads saved files, changes nothing.

    python3 audit_styles.py STYLES [--base BASE.css] [--exceptions EXCEPTIONS.json]

STYLES is a folder you fill from the Service Studio MCP:

  report.json      the whole response of applyModelApiCode to list_styles.cs
  OWNER.css        only for a text the message cut off, such as block.Components.TrackCard.css

BASE.css is the OutSystems UI style sheet the published app serves, saved from the browser.
Without it nobody can tell a variable that is defined nowhere, so that check does not run.

EXCEPTIONS.json is a list of findings the user decided to keep. Each entry has "kind", "owner"
and "reason", and: "selector", "property" and "value" for a literal; "variable" for a variable;
"style" for an inline style; nothing more for a placement (CSS that stays in its block or screen).

Exit code 0 no findings and every check ran, 1 findings, 2 unusable input, or no findings but
a check did not run. The report lists those checks under "not_checked" either way.
Python 3.9+, standard library.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

from lambda_kit import theme_editor_end

REPORT = "report.json"
FINDINGS = ("literals", "defined_twice", "undefined", "outside_theme", "inline_styles", "unused_exceptions")
EXCEPTION_FIELDS = {"literal": {"selector", "property", "value"}, "variable": {"variable"}, "inline": {"style"}, "placement": set()}
_COLOUR_NAMES = """
    aliceblue antiquewhite aqua aquamarine azure beige bisque black blanchedalmond blue blueviolet brown burlywood cadetblue
    chartreuse chocolate coral cornflowerblue cornsilk crimson cyan darkblue darkcyan darkgoldenrod darkgray darkgreen darkgrey
    darkkhaki darkmagenta darkolivegreen darkorange darkorchid darkred darksalmon darkseagreen darkslateblue darkslategray
    darkslategrey darkturquoise darkviolet deeppink deepskyblue dimgray dimgrey dodgerblue firebrick floralwhite forestgreen
    fuchsia gainsboro ghostwhite gold goldenrod gray green greenyellow grey honeydew hotpink indianred indigo ivory khaki
    lavender lavenderblush lawngreen lemonchiffon lightblue lightcoral lightcyan lightgoldenrodyellow lightgray lightgreen
    lightgrey lightpink lightsalmon lightseagreen lightskyblue lightslategray lightslategrey lightsteelblue lightyellow lime
    limegreen linen magenta maroon mediumaquamarine mediumblue mediumorchid mediumpurple mediumseagreen mediumslateblue
    mediumspringgreen mediumturquoise mediumvioletred midnightblue mintcream mistyrose moccasin navajowhite navy oldlace olive
    olivedrab orange orangered orchid palegoldenrod palegreen paleturquoise palevioletred papayawhip peachpuff peru pink plum
    powderblue purple rebeccapurple red rosybrown royalblue saddlebrown salmon sandybrown seagreen seashell sienna silver skyblue
    slateblue slategray slategrey snow springgreen steelblue tan teal thistle tomato turquoise violet wheat white whitesmoke
    yellow yellowgreen"""
_COLOUR_NAME = re.compile(r"(?<![\w.-])(?:" + "|".join(_COLOUR_NAMES.split()) + r")(?![\w.-])", re.I)
_COLOUR_PROPERTY = re.compile(r"color|background|border|shadow|fill|stroke|outline")
_COLOUR = re.compile(r"#[0-9a-f]{3,8}\b|(?<![\w-])(?:(?:rgb|hsl)a?|hwb|(?:ok)?(?:lab|lch)|color)\([^()]*\)", re.I)
_LENGTH_PROPERTY = re.compile(r"(?:margin|padding).*|(?:grid-)?(?:row-|column-)?gap|font(?:-size)?|.*radius")
# ponytail: absolute and font-relative units only; add %, vw and vh when a theme keeps its spacing in them.
_LENGTH = re.compile(r"(?<![\w.])-?(?:\d+\.?\d*|\.\d+)(?:px|rem|em|pt)\b", re.I)
_STRING = re.compile(r"""\"(?:\\.|[^"\\])*\"|'(?:\\.|[^'\\])*'""", re.S)
_HIDDEN = "\0"


def _units(text):
    """The length C# gives a string: UTF-16 units."""
    return len(text.encode("utf-16-le", "surrogatepass")) // 2


def read_styles(folder):
    """(sheets, inline, missing) from the saved response to list_styles.cs.

    A text the message cut off is read from OWNER.css in the folder. `missing` names the
    owners whose whole text is in neither place.
    """
    data = json.loads((Path(folder) / REPORT).read_text(encoding="utf-8-sig"))
    message = data.get("exceptionMessage") if isinstance(data, dict) else None
    if not isinstance(message, str) or not message.startswith("STYLES\n"):
        raise ValueError(f"{REPORT} is not a response to list_styles.cs: its message does not start with STYLES")
    index, found, texts = message.partition("\nTEXTS\n")
    if not found:
        raise ValueError(f"{REPORT} was cut inside its index, so nothing says which styles are missing")
    texts = texts.encode("utf-16-le", "surrogatepass")
    sheets, inline, missing = [], [], []
    for line in index.split("\n")[1:]:
        row = line.split("\t", 3 if line.startswith("inline\t") else -1)
        if row[0] == "inline" and len(row) == 4:
            inline.append({"owner": f"{row[1]}.{row[2]}", "style": row[3]})
            continue
        if row[0] != "sheet" or len(row) != 5 or not row[4].isdecimal():
            raise ValueError(f"{REPORT} has an index line this tool does not know: {line!r}")
        owner, length = f"{row[1]}.{row[2]}", int(row[4])
        # Taken by length, because a style sheet may itself hold a line that starts with @@@.
        header = f"@@@ {owner}\n".encode("utf-16-le")
        body = texts[len(header):len(header) + 2 * length] if texts.startswith(header) else b""
        texts = texts[len(header) + 2 * length + 2:]
        css = body.decode("utf-16-le", "surrogatepass") if len(body) == 2 * length else None
        file = Path(folder) / f"{owner}.css"
        if css is None and file.is_file():
            css = file.read_bytes().decode("utf-8-sig").replace("\r", "").rstrip()
        if css is None or _units(css) != length:
            missing.append(owner)
        else:
            sheets.append({"kind": row[1], "owner": owner, "base": row[3], "css": css})
    return sheets, inline, missing


def declarations(css):
    """Every declaration as (selector, property, value, spelling); ValueError when the CSS is broken.

    The selector carries the at-rules around it. The spelling is the declaration as written,
    which is what replace_each needs.
    """
    found, selectors, part, depth, at = [], [], "", 0, 0
    while at < len(css):
        char, end = css[at], at + 1
        if css.startswith("/*", at):
            end = css.find("*/", at + 2) + 2
            if end == 1:
                raise ValueError("a comment is not closed")
            part, at = part + " ", end
            continue
        if char in "\"'":
            while css[end:end + 1] not in (char, "", "\n"):
                end += 2 if css[end] == "\\" else 1
            if css[end:end + 1] != char:
                raise ValueError("a string is not closed")
            end += 1
        elif char == "\\":
            end += 1
        elif char == "(":
            depth += 1
        elif char == ")":
            depth -= 1
        elif not depth and char in "{};":
            text, part, at = part.strip(), "", end
            if char == "{":
                selectors.append(" ".join(text.split()))
                continue
            name, colon, value = text.partition(":")
            if selectors and colon:
                found.append((" > ".join(selectors), name.strip(), value.strip(), text))
            if char == "}":
                if not selectors:
                    raise ValueError("a } has no {")
                selectors.pop()
            continue
        part, at = part + css[at:end], end
    if selectors or depth:
        raise ValueError("a { or ( is not closed")
    return found


def _visible(value):
    """The value without its strings and without what var(...) and url(...) hold."""
    value = _STRING.sub(_HIDDEN, value)
    while True:
        call = re.search(r"\b(?:var|url)\(", value, re.I)
        if not call:
            return value
        depth, at = 1, call.end()
        while depth and at < len(value):
            depth += {"(": 1, ")": -1}.get(value[at], 0)
            at += 1
        value = value[:call.start()] + _HIDDEN + value[at:]


def _normal(value):
    value = re.sub(r" ?([,()/]) ?", r"\1", " ".join(value.lower().split()))  # rgb(1 10 0) is not rgb(11 0 0)
    short = re.fullmatch(r"#([0-9a-f]{3,4})", value)
    return "#" + "".join(digit * 2 for digit in short[1]) if short else value


def _literals(name, value):
    """The colours and lengths written out in one declaration, each once."""
    name, value = name.lower(), _visible(value)
    if name.startswith("--"):
        return []
    found = [colour for colour in _COLOUR.findall(value) if _HIDDEN not in colour]
    if _COLOUR_PROPERTY.search(name):
        found += _COLOUR_NAME.findall(value)
    if _LENGTH_PROPERTY.fullmatch(name):
        found += [length for length in _LENGTH.findall(value) if float(re.match(r"[-\d.]+", length)[0])]
    return list(dict.fromkeys(map(_normal, found)))


def _read_css(owner, css):
    try:
        return declarations(css)
    except ValueError as exc:
        raise ValueError(f"{owner}: {exc}") from None


def _read_exceptions(path):
    """{key of a finding: the entry that keeps it}."""
    entries = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    if not isinstance(entries, list):
        raise ValueError("the exceptions must be a JSON list")
    kept = {}
    for entry in entries:
        fields = EXCEPTION_FIELDS.get(str(entry.get("kind"))) if isinstance(entry, dict) else None
        if fields is None or set(entry) != fields | {"kind", "owner", "reason"} or not all(
                isinstance(text, str) and text.strip() for text in entry.values()):
            raise ValueError(f"an exception needs a known kind, its fields and a reason: {json.dumps(entry, ensure_ascii=False)}")
        details = {"literal": lambda: (" ".join(entry["selector"].split()), entry["property"].lower(), _normal(entry["value"])),
                   "variable": lambda: (entry["variable"],), "inline": lambda: (entry["style"].strip(),), "placement": tuple}
        kept[(entry["kind"], entry["owner"], *details[entry["kind"]]())] = entry
    return kept


def audit(folder, base=None, exceptions=None):
    """The report as a dict; see the top of this file. `base` and `exceptions` are paths or None."""
    sheets, inline, missing = read_styles(folder)
    kept = _read_exceptions(exceptions) if exceptions else {}
    used = set()

    def keep(*key):
        if key in kept:
            used.add(key)
        return key in kept

    defined = {}  # {variable: every (owner, selector, value) it is given}; the base style sheet has no owner

    def define(owner, found):
        for selector, name, value, _ in found:
            if name.startswith("--"):
                defined.setdefault(name, []).append((owner, selector, _normal(value)))

    def offered(value, found):
        """The variables that hold `value` at every one of these places: the last definition that reaches it counts."""
        def reads(place, owner, selector):
            shared = owner in (None, place["owner"]) or (owner.startswith("theme.") and not place["owner"].startswith("theme."))
            return shared and bool({":root", "html"} & {part.strip() for part in selector.split(",")})

        def holds(given, place):
            own = [held for owner, selector, held in given if (owner, selector) == (place["owner"], place["selector"])]
            return (own or [held for owner, selector, held in given if reads(place, owner, selector)] or [None])[-1]
        return sorted(name for name, given in defined.items() if all(holds(given, place) == value for place in found))

    if base is not None:
        define(None, _read_css("the base style sheet", Path(base).read_bytes().decode("utf-8-sig")))
    base_names = set(defined)
    places, twice, uses = {}, [], {}
    for sheet in sheets:
        owner, css = sheet["owner"], sheet["css"]
        end = theme_editor_end(css) if sheet["kind"] == "theme" else 0
        define(owner, _read_css(owner, css[:end]))
        own = _read_css(owner, css[end:])
        definitions = Counter((selector, name) for selector, name, _, _ in own if name.startswith("--"))
        define(owner, own)
        twice += [{"variable": name, "owner": owner, "selector": selector, "count": count}
                  for (selector, name), count in definitions.items() if count > 1 and not keep("variable", owner, name)]
        for selector, name, value, spelling in own:
            place = {"owner": owner, "selector": selector, "property": name, "spelling": spelling}
            for literal in _literals(name, value):
                if not keep("literal", owner, selector, name.lower(), literal):
                    places.setdefault(literal, []).append(place)
            for variable in dict.fromkeys(re.findall(r"\bvar\(\s*(--[\w-]+)\s*\)", _STRING.sub("", value))):
                uses.setdefault(variable, []).append(place)

    not_checked = []
    if base is None:
        not_checked.append("Variables used but not defined, and the generation: give the base style sheet with --base.")
    if missing:
        not_checked.append("Styles whose text is missing or of another length than the index says: " + ", ".join(missing) + ".")
    if not any(owner.startswith("theme.") for owner in missing + [sheet["owner"] for sheet in sheets]):
        not_checked.append("The theme: this module has no theme of its own, so audit the module that holds the one it uses.")
    undefined = [] if not_checked else [
        {"variable": variable, "places": left} for variable, found in uses.items() if variable not in defined
        for left in [[place for place in found if not keep("variable", place["owner"], variable)]] if left]
    return {
        "generation": {(True, False): "classic", (False, True): "3.x"}.get(
            ("--font-size-base" in base_names, "--color-text" in base_names), "unknown"),
        "not_checked": not_checked,
        "literals": sorted(({"value": value, "count": len(found), "variables": offered(value, found),
                             "places": found} for value, found in places.items()),
                           key=lambda literal: -literal["count"]),
        "defined_twice": twice,
        "undefined": undefined,
        "outside_theme": [sheet["owner"] for sheet in sheets if sheet["kind"] != "theme" and not keep("placement", sheet["owner"])],
        "inline_styles": [style for style in inline if not keep("inline", style["owner"], style["style"].strip())],
        # An exception is stale only when the check that would have used it ran.
        "unused_exceptions": [entry for key, entry in kept.items()
                              if key not in used and key[1] not in missing and not (key[0] == "variable" and not_checked)],
    }


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("styles")
    cli.add_argument("--base")
    cli.add_argument("--exceptions")
    args = cli.parse_args()
    try:
        found = audit(args.styles, args.base, args.exceptions)
    except (OSError, ValueError) as exc:
        cli.exit(2, f"Invalid input: {exc}\n")
    sys.stdout.buffer.write((json.dumps(found, indent=2, ensure_ascii=False) + "\n").encode("utf-8"))  # bytes: Arabic survives any console
    sys.exit(1 if any(found[kind] for kind in FINDINGS) else 2 if found["not_checked"] else 0)
