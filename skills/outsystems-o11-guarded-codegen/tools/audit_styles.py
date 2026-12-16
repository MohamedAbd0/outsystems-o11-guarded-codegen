"""Report what is not unified in the styles of an O11 module, from a saved report.

Python 3.9+, standard library.
"""
import json
from pathlib import Path

REPORT = "report.json"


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
