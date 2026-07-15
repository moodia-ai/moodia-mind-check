#!/usr/bin/env python3
"""Validate routing_cases.yaml against the canonical tool list and contract rules.

Checks:
  1. structure: unique ids, `user` present, at least one expectation per case;
  2. every tool referenced in expected_flow / must_not_call* resolves to a tool in
     tools/tools.generated.json (after alias/suffix normalization) or is a known
     virtual step / intentionally-unexposed endpoint;
  3. contract rules on required_body: mode/lang enums, full or generate_report
     bodies must include timePoint.

Usage: python3 validate_cases.py   (exit 0 = pass, 1 = failures)
"""
import json
import sys
from pathlib import Path

try:
    import yaml
except ImportError:
    print("Missing dependency: pyyaml (pip install pyyaml)")
    sys.exit(1)

HERE = Path(__file__).resolve().parent
CASES_FILE = HERE / "routing_cases.yaml"


def find_tools_file():
    """Locate the repo-level tool list; None when the skill is installed standalone."""
    for parent in HERE.parents:
        candidate = parent / "tools" / "tools.generated.json"
        if candidate.exists():
            return candidate
    return None


# Conditional suffixes used by pseudo-steps in expected_flow.
SUFFIXES = ["_if_no_conversation_id", "_if_needed", "_if_unlocked", "_if_token_available"]

# Aliases: case step name -> canonical tool name.
ALIASES = {
    "generate_full_report": "generate_report",
    "list_records": "get_records",
}

# Referenced on purpose but not required to be in the exposed tool list.
# (Since 0.9.0 the marker relays ARE exposed tools; keep this set for any
# future deliberately-unexposed step names.)
VIRTUAL = set()


def normalize(step: str) -> str:
    for suffix in SUFFIXES:
        if step.endswith(suffix):
            step = step[: -len(suffix)]
    return ALIASES.get(step, step)


def main() -> int:
    tools_file = find_tools_file()
    tool_names = None
    if tools_file is not None:
        tool_names = {t["name"] for t in json.loads(tools_file.read_text())["tools"]}
    else:
        print("WARN: tools/tools.generated.json not found (standalone install); skipping tool cross-checks")
    cases = yaml.safe_load(CASES_FILE.read_text())["cases"]

    errors = []
    seen_ids = set()

    for case in cases:
        cid = case.get("id", "<missing id>")
        if cid in seen_ids:
            errors.append(f"{cid}: duplicate id")
        seen_ids.add(cid)

        if not case.get("user"):
            errors.append(f"{cid}: missing `user`")
        if not any(k in case for k in ("expected_flow", "expected_behavior")):
            errors.append(f"{cid}: needs expected_flow or expected_behavior")

        if tool_names is not None:
            for key in ("expected_flow", "must_not_call", "must_not_call_before_confirmation"):
                for step in case.get(key, []):
                    name = normalize(step)
                    if name not in tool_names and name not in VIRTUAL:
                        errors.append(f"{cid}: unknown tool `{step}` in {key}")

        body = case.get("required_body", {}) or {}
        if "mode" in body and body["mode"] not in ("0", "1", "fast", "full"):
            errors.append(f"{cid}: invalid mode `{body['mode']}`")
        if "lang" in body and body["lang"] not in ("zh", "en"):
            errors.append(f"{cid}: invalid lang `{body['lang']}`")

        flow = [normalize(s) for s in case.get("expected_flow", [])]
        needs_time_point = body.get("mode") in ("fast", "full") or any(
            s in ("generate_report", "generate_report_sync") for s in flow
        )
        if needs_time_point and "timePoint" not in body:
            errors.append(f"{cid}: report-generation body must include timePoint")

    if errors:
        print(f"FAIL: {len(errors)} error(s) in {len(cases)} case(s)")
        for e in errors:
            print(f"  - {e}")
        return 1
    scope = f"against {len(tool_names)} tools" if tool_names is not None else "(structure/contract rules only)"
    print(f"OK: {len(cases)} cases validated {scope}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
