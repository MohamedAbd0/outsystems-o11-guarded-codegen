"""Compare normalized, selected model evidence. Input schema is illustrated in examples/."""
import argparse
from collections import Counter
import json
from pathlib import Path
import sys


def read_json(path):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise ValueError(f"duplicate field {key}")
            result[key] = value
        return result
    return json.loads(Path(path).read_text(encoding="utf-8"), object_pairs_hook=unique)


def validate(snapshot):
    if not isinstance(snapshot, dict):
        raise ValueError("expected a snapshot object")
    for name in ("module", "base_revision"):
        if not isinstance(snapshot.get(name), str) or not snapshot[name].strip():
            raise ValueError(f"missing {name}")
    protected = snapshot.get("protected")
    if not isinstance(protected, dict):
        raise ValueError("protected must be a map of stable element IDs")
    for key, item in protected.items():
        if not key or not isinstance(item, dict) or not isinstance(item.get("kind"), str):
            raise ValueError(f"invalid protected element {key}")
        for field, cls in (("parameters", dict), ("nodes", dict), ("edges", list), ("bindings", dict)):
            if not isinstance(item.get(field), cls):
                raise ValueError(f"invalid {key}.{field}")
    if not isinstance(snapshot.get("diagnostics"), list):
        raise ValueError("diagnostics must be an array")
    for d in snapshot["diagnostics"]:
        if not isinstance(d, dict) or not all(isinstance(d.get(k), str) and d[k] for k in ("element", "rule", "severity", "detail")):
            raise ValueError("a diagnostic needs element, rule, severity and detail")
        if d["severity"].lower() not in {"error", "warning", "info"}:
            raise ValueError(f"unknown diagnostic severity: {d['severity']}")


def compare(before, after):
    for item in (before, after):
        validate(item)
    errors, warnings = [], []
    for field in ("module", "base_revision"):
        if before[field] != after[field]:
            errors.append(f"different {field}")
    for key, previous in before["protected"].items():
        current = after["protected"].get(key)
        if current is None:
            errors.append(f"missing protected element {key}")
            continue
        for field in sorted(set(previous) | set(current)):
            if field not in previous or field not in current or previous[field] != current[field]:
                errors.append(f"changed protected element {key}.{field}")
    def diagnostics(snapshot):
        return Counter((d["severity"].lower(), d["element"], d["rule"], d["detail"])
                       for d in snapshot["diagnostics"])
    for (severity, element, rule, detail), count in (diagnostics(after) - diagnostics(before)).items():
        message = f"{severity} {element} {rule} x{count}: {detail}"
        if severity == "error":
            errors.append(message)
        elif severity == "warning":
            warnings.append(message)
    return errors, warnings


if __name__ == "__main__":
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument("baseline")
    cli.add_argument("candidate")
    args = cli.parse_args()
    try:
        errors, warnings = compare(read_json(args.baseline), read_json(args.candidate))
    except (OSError, ValueError) as exc:
        cli.exit(2, f"Invalid input: {exc}\n")
    print(json.dumps({"passed": not errors, "errors": errors, "warnings": warnings}, indent=2))
    sys.exit(1 if errors else 0)
