"""Compare what Studio reported before a change with what it reports after it.

    python3 verify_candidate.py BEFORE AFTER

BEFORE and AFTER are folders you fill from the Service Studio MCP:

  messages.json    the JSON returned by getValidationMessages, or the whole response of
                   applyModelApiCode (a dry run included): anything with "validationMessages"
  any other file   the text a read tool (getScreen, getClientAction, ...) returned for an
                   element the change must not touch, saved under the same name in both folders

A new error fails. A new warning is listed. A protected file that differs or is missing fails.
Diagnostics are matched by element, rule and detail, never by count, so an old error that
was swapped for a new one is still caught. Python 3.9+, standard library.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

MESSAGES = "messages.json"


def diagnostics(folder):
    """Counter of (severity, element, rule, detail), plus a readable location for each."""
    data = json.loads((Path(folder) / MESSAGES).read_text(encoding="utf-8"))
    messages = data.get("validationMessages") if isinstance(data, dict) else None
    if not isinstance(messages, list):
        raise ValueError(f"{folder}/{MESSAGES} has no validationMessages list")
    found, where = Counter(), {}
    for message in messages:
        element = message.get("ownerKey") or message.get("ownerPath")
        severity = str(message.get("type", "")).lower()
        if not element or not message.get("id") or severity not in {"error", "warning", "info"}:
            raise ValueError(f"{folder}/{MESSAGES}: a message needs ownerKey or ownerPath, id and type")
        identity = (severity, element, message["id"], message.get("detail") or message.get("message") or "")
        found[identity] += 1
        where[identity] = message.get("ownerPath") or element
    return found, where


def _lines(path):
    lines = [line.rstrip() for line in path.read_text(encoding="utf-8").splitlines()]
    while lines and not lines[-1]:
        lines.pop()
    return lines


def compare(before, after):
    """(errors, warnings, resolved) as lists of sentences."""
    before, after = Path(before), Path(after)
    old, _ = diagnostics(before)
    new, where = diagnostics(after)
    errors, warnings = [], []
    for identity, count in sorted((new - old).items()):
        severity, _, rule, detail = identity
        line = f"new {severity} at {where[identity]} [{rule}]" + (f" x{count}" if count > 1 else "") + f": {detail}"
        (errors if severity == "error" else warnings if severity == "warning" else []).append(line)
    resolved = [f"{severity} gone [{rule}]: {detail}" for (severity, _, rule, detail) in sorted((old - new))]
    for path in sorted(before.iterdir()):
        if path.name == MESSAGES or path.name.startswith(".") or not path.is_file():
            continue
        twin = after / path.name
        if not twin.is_file():
            errors.append(f"protected element missing after the change: {path.name}")
            continue
        was, now = _lines(path), _lines(twin)
        if was != now:
            at = next((i for i, (a, b) in enumerate(zip(was, now)) if a != b), min(len(was), len(now)))
            errors.append(f"protected element changed: {path.name}, first difference at line {at + 1}")
    return errors, warnings, resolved


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    cli.add_argument("before")
    cli.add_argument("after")
    args = cli.parse_args()
    try:
        errors, warnings, resolved = compare(args.before, args.after)
    except (OSError, ValueError) as exc:
        cli.exit(2, f"Invalid input: {exc}\n")
    print(json.dumps({"passed": not errors, "errors": errors, "warnings": warnings, "resolved": resolved},
                     indent=2, ensure_ascii=False))
    sys.exit(1 if errors else 0)
