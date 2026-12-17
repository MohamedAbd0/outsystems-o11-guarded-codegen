"""Compare what Studio reported before a change with what it reports after it.

    python3 verify_candidate.py BEFORE AFTER [--expect RULE_ID]

BEFORE and AFTER are folders you fill from the Service Studio MCP:

  messages.json    the JSON returned by getValidationMessages, or the whole response of
                   applyModelApiCode (a dry run included): anything with "validationMessages"
  any other file   the text a read tool (getScreen, getClientAction, ...) returned for an
                   element the change must not touch, saved under the same name in both folders

A new error fails. A new warning is listed. A protected file that differs or is missing fails.
Diagnostics are matched by element, rule and detail, never by count, so an old error that
was swapped for a new one is still caught.

--expect names a rule whose new errors are known to come with this kind of change, such as
InvalidIconLibrary after any theme edit. They are listed with the warnings and do not fail.

When a messages.json is an applyModelApiCode response, that run must have finished:
"DRYRUN", or a saved candidate. A run stopped by a guard or a crash is refused (exit 2) on
either side, because its diagnostics describe a model the lambda never finished editing. After
a dry run nothing was saved, so protected files need not be in AFTER; those that are get compared.

Exit code 0 passed, 1 new error or protected element changed, 2 unusable input.
Python 3.9+, standard library.
"""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys

MESSAGES = "messages.json"


def response(folder):
    """The parsed messages.json of a folder: a JSON object with a validationMessages list."""
    data = json.loads((Path(folder) / MESSAGES).read_text(encoding="utf-8-sig"))
    if not isinstance(data, dict) or not isinstance(data.get("validationMessages"), list):
        raise ValueError(f"{folder}/{MESSAGES} has no validationMessages list")
    return data


def is_dry_run(folder, data):
    """True for a dry run, False for anything else usable; a run that did not finish raises."""
    if "exceptionMessage" not in data:  # getValidationMessages, not an apply
        return False
    stopped = data["exceptionMessage"] or ""
    if stopped == "DRYRUN" and data.get("mutatedOmlPath"):
        raise ValueError(f"{folder}/{MESSAGES} contradicts itself: a dry run saves nothing, yet it names a saved file")
    if stopped != "DRYRUN" and (stopped or not data.get("mutatedOmlPath")):
        raise ValueError(f"{folder}/{MESSAGES} is a run that did not finish: "
                         + (str(stopped) or ("the code threw without a message, see its exceptionStackTrace" if data.get("exceptionStackTrace")
                                           else "empty message and nothing saved, so the runner crashed")))
    return stopped == "DRYRUN"


def diagnostics(folder, data):
    """Counter of (severity, element, rule, detail), plus a readable location for each."""
    found, where = Counter(), {}
    for message in data["validationMessages"]:
        if not isinstance(message, dict):
            raise ValueError(f"{folder}/{MESSAGES}: every message must be a JSON object")
        element = message.get("ownerKey") or message.get("ownerPath")
        severity = str(message.get("type", "")).lower()
        if not element or not message.get("id") or severity not in {"error", "warning", "info"}:
            raise ValueError(f"{folder}/{MESSAGES}: a message needs ownerKey or ownerPath, id and type")
        identity = (severity, str(element), str(message["id"]), str(message.get("detail") or message.get("message") or ""))
        found[identity] += 1
        where[identity] = str(message.get("ownerPath") or element)
    return found, where


def _lines(path):
    lines = [line.rstrip() for line in path.read_text(encoding="utf-8").splitlines()]
    while lines and not lines[-1]:
        lines.pop()
    return lines


def compare(before, after, expect=()):
    """(errors, warnings, resolved) as lists of sentences. New errors of a rule in `expect` count as warnings."""
    before, after = Path(before), Path(after)
    result = response(after)
    dry_run = is_dry_run(after, result)
    baseline = response(before)
    is_dry_run(before, baseline)
    old, _ = diagnostics(before, baseline)
    new, where = diagnostics(after, result)
    errors, warnings = [], []
    for identity, count in sorted((new - old).items()):
        severity, _, rule, detail = identity
        expected = severity == "error" and rule in expect
        line = f"{'expected' if expected else 'new'} {severity} at {where[identity]} [{rule}]" + (f" x{count}" if count > 1 else "") + f": {detail}"
        (warnings if expected or severity == "warning" else errors if severity == "error" else []).append(line)
    resolved = [f"{severity} gone [{rule}]: {detail}" for (severity, _, rule, detail) in sorted((old - new))]
    for path in sorted(before.iterdir()):
        if path.name == MESSAGES or path.name.startswith(".") or not path.is_file():
            continue
        twin = after / path.name
        if not twin.is_file():
            if not dry_run:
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
    cli.add_argument("--expect", action="append", default=[], metavar="RULE_ID")
    args = cli.parse_args()
    try:
        errors, warnings, resolved = compare(args.before, args.after, args.expect)
    except (OSError, ValueError) as exc:
        cli.exit(2, f"Invalid input: {exc}\n")
    report = json.dumps({"passed": not errors, "errors": errors, "warnings": warnings, "resolved": resolved},
                        indent=2, ensure_ascii=False)
    sys.stdout.buffer.write((report + "\n").encode("utf-8"))  # bytes: Arabic details survive any console
    sys.exit(1 if errors else 0)
