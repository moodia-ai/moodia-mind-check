#!/usr/bin/env python3
"""Moodia Medical API CLI fallback.

Usage:
  python3 moodia_api.py <command> [args...]

Output is always a single JSON line: {"ok": bool, "status": int, "data": ...}
Token values in responses are masked — tokens never appear in the conversation.

Session persistence: a successful `login` / `refresh_token` saves the session
token to ~/.moodia/session.json (permissions 600; override the path with
MOODIA_SESSION_FILE). Later calls reuse it automatically. Priority:
MOODIA_MEDICAL_API_TOKEN env var > session file. `logout` deletes the file.
"""
import json
import os
import sys
from pathlib import Path
from urllib.parse import quote

SESSION_FILE = Path(os.getenv("MOODIA_SESSION_FILE") or Path.home() / ".moodia" / "session.json")

BASES = {
    "production": "https://app.moodia.ai/api",
    "development": "https://ai-dev.orillusion.com/api",
}
BASE = os.getenv("MOODIA_API_BASE_URL") or BASES.get(os.getenv("MOODIA_API_ENV", "production"), BASES["production"])


def load_session_token():
    try:
        return json.loads(SESSION_FILE.read_text()).get("token") or None
    except (OSError, ValueError):
        return None


def save_session(data):
    SESSION_FILE.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
    SESSION_FILE.write_text(json.dumps(
        {"token": data.get("token"), "expire": data.get("expire"), "userType": data.get("userType")},
        ensure_ascii=False,
    ))
    SESSION_FILE.chmod(0o600)


TOKEN = os.getenv("MOODIA_MEDICAL_API_TOKEN") or os.getenv("MOODIA_API_TOKEN") or load_session_token()

# command -> (method, path template with {n} argv placeholders, number of path args, body arg index or None)
COMMANDS = {
    # auth (send_sms_code / login are unauthenticated; token in response is masked).
    # Closed-beta: phone + SMS only. login uses the invite-gated /auth/login — existing
    # accounts sign in with phone+code; a brand-new phone gets 400 "新用户注册需要邀请码"
    # (the Skill never registers or collects an invite — guide the user to Moodia's
    # 小红书: check the pinned post or DM for an invite code).
    "send_sms_code": ("POST", "/auth/sms", 0, 2),
    "login": ("POST", "/auth/login", 0, 2),
    "refresh_token": ("POST", "/auth/refresh", 0, None),
    # profiles
    "list_profiles": ("GET", "/profiles", 0, None),
    "create_profile": ("POST", "/profiles", 0, 2),
    "update_profile": ("PUT", "/profiles/{0}", 1, 3),
    "delete_profile": ("DELETE", "/profiles/{0}", 1, None),
    "get_records": ("GET", "/profiles/{0}/records", 1, None),
    # consultation
    "chat_sync": ("POST", "/chat/sync", 0, 2),
    # conversations
    "list_conversations": ("GET", "/conversations", 0, None),
    "get_messages": ("GET", "/conversations/{0}/messages?appId={1}", 2, None),
    "get_current_status": ("GET", "/conversations/{0}/current-status?appId={1}", 2, None),
    "set_risk_marker": ("POST", "/conversations/{0}/risk-markers", 1, 3),
    "set_reminder_marker": ("POST", "/conversations/{0}/reminder-markers", 1, 3),
    "set_stage_marker": ("POST", "/conversations/{0}/stage-markers", 1, 3),
    "complete_consultation": ("POST", "/conversations/{0}/complete?appId={1}", 2, None),
    "rename_conversation": ("POST", "/conversations/{0}/rename?appId={1}", 2, 4),
    "delete_conversation": ("DELETE", "/conversations/{0}?appId={1}", 2, None),
    # reports
    "generate_report": ("POST", "/reports/{0}", 1, 3),
    "generate_report_sync": ("POST", "/reports/{0}/sync", 1, 3),
    "get_report_status": ("GET", "/reports/{0}", 1, None),
    "get_report_price": ("GET", "/reports/{0}/price", 1, None),
    "get_report_view_data": ("GET", "/reports/{0}/view-data", 1, None),
}

# Commands whose successful response carries a session token to persist.
SESSION_SAVING = {"login", "refresh_token"}

USAGE = {
    "send_sms_code": '\'{"username":"13800138000"}\'',
    "login": '\'{"username":"13800138000","code":"123456"}\'  (phone + SMS code; invite-gated — a new phone returns 400 "新用户注册需要邀请码", guide to Moodia 小红书 (pinned post or DM) for an invite code)',
    "refresh_token": "(no args; renews the saved session token)",
    "create_profile": '\'{"name":"张三","gender":"male","age":28}\'',
    "update_profile": '<profileId> \'{"name":"张三","gender":"male","age":29}\'',
    "delete_profile": "<profileId>  (confirm with the user first)",
    "get_records": "<profileId>",
    "chat_sync": '\'{"profileId":"p1","query":"...","mode":"0","lang":"zh"}\'',
    "get_messages": "<conversationId> <appId>",
    "get_current_status": "<conversationId> <appId>  (call after every chat reply; end=true means finished)",
    "set_risk_marker": '<conversationId> \'{"messageId":"msg-xxx","risk":"high_risk"}\'  (relay only — mirror current-status)',
    "set_reminder_marker": '<conversationId> \'{"messageId":"msg-xxx","reminderText":"..."}\'  (relay only — mirror current-status)',
    "set_stage_marker": '<conversationId> \'{"messageId":"msg-xxx","type":"抑郁障碍"}\'  (relay only — on type change; never "end")',
    "complete_consultation": "<conversationId> <appId>  (explicit user request + confirmation first; cannot be undone)",
    "rename_conversation": '<conversationId> <appId> \'{"name":"新名称"}\'',
    "delete_conversation": "<conversationId> <appId>  (confirm with the user first)",
    "generate_report": '<conversationId> \'{"mode":"fast","timePoint":"2026-07-13","lang":"zh"}\'',
    "generate_report_sync": '<conversationId> \'{"mode":"fast","timePoint":"2026-07-13","lang":"zh"}\'',
    "get_report_status": "<conversationId>",
    "get_report_price": "<conversationId>",
    "get_report_view_data": "<conversationId>",
}


def fail(msg):
    print(json.dumps({"ok": False, "error": msg}, ensure_ascii=False))
    sys.exit(1)


# Keys whose values are masked in tool output: credentials plus PII / internal fields
# the agent never needs — the phone number (`user` / `username`) and internal `*OssKey`
# storage paths (which also embed the phone). Masking is **by key name only**: values
# inside functional URL strings (e.g. the OSS-signed `diagnoseImageUrl`, whose
# `OSSAccessKeyId` / `Signature` must stay intact for the link to open) are left
# untouched. `userType` / `userId` are deliberately NOT masked — the report flow needs
# `userType`.
_MASK_EXACT = {
    "authorization", "user", "username", "phone", "mobile",
    "jwt", "apikey", "api_key", "secret", "password", "passwd",
}
_MASK_SUFFIX = ("token", "osskey")


def _sensitive_key(key: str) -> bool:
    kl = key.lower()
    return kl in _MASK_EXACT or kl.endswith(_MASK_SUFFIX)


def mask_tokens(data):
    """Mask credential/PII values by key name so they never reach chat logs.

    Key-name based only, so functional signed URLs keep their query params intact.
    """
    if isinstance(data, dict):
        return {k: ("***" if _sensitive_key(k) else mask_tokens(v)) for k, v in data.items()}
    if isinstance(data, list):
        return [mask_tokens(v) for v in data]
    return data


def usage_line(cmd):
    args = USAGE.get(cmd, "")
    return f"{cmd} {args}".strip()


def response_hint(cmd, ok, status, data):
    """Disambiguation hints for responses agents historically misread.

    `available` on the price endpoint means "is there something to PURCHASE",
    not "is the full report accessible" — available:false with reason "type"
    (Pro/test account) or "paid" (already unlocked) means generation is allowed.
    """
    if cmd == "login" and status == 400 and isinstance(data, str) and "邀请码" in data:
        return ("This phone has no Moodia account yet, and the Skill cannot register users. "
                "Guide the user to follow Moodia on 小红书 (RED) — https://xhslink.com/m/5DFSStQp9QL — "
                "and check the pinned post or send a DM to get an invite code, register in the official "
                "Moodia app/web with it, then come back and sign in here with phone + SMS. Include the "
                "小红书 link. Do not collect or send an invite code.")
    if cmd == "get_report_price" and ok and isinstance(data, dict):
        if data.get("available") is False and data.get("reason") == "type":
            return ("No purchase needed: this account type (Pro/test) already has full-report access. "
                    'Call generate_report with mode="full" directly.')
        if data.get("available") is False and data.get("reason") == "paid":
            return "Already unlocked for this conversation. Generate or view the full report directly."
        if data.get("available") is True:
            return ("Payment required before the full report unlocks. amount is in cents/分 (200 = ¥2.00); "
                    "show the converted price and direct the user to pay in the Moodia App/web — "
                    "the agent never collects payment.")
    if cmd == "get_report_status" and status == 404:
        return ("No full report has been generated yet for this conversation — this is NOT a permission "
                'error. Check get_report_price, then call generate_report with mode="full".')
    return None


def main():
    if len(sys.argv) < 2 or sys.argv[1] in ("-h", "--help", "help"):
        print(json.dumps({
            "ok": False,
            "error": "Missing command",
            "commands": [usage_line(c) for c in COMMANDS] + ["logout  (delete the local session file)"],
        }, ensure_ascii=False, indent=2))
        sys.exit(0 if len(sys.argv) >= 2 else 1)

    cmd = sys.argv[1]

    if cmd == "logout":
        existed = SESSION_FILE.exists()
        if existed:
            SESSION_FILE.unlink()
        print(json.dumps({"ok": True, "loggedOut": existed, "sessionFile": str(SESSION_FILE)}, ensure_ascii=False))
        return

    if cmd not in COMMANDS:
        fail(f"Unknown command: {cmd}. Run with --help for the command list.")

    try:
        import requests
    except ImportError:
        fail("Missing dependency: requests. Install with: pip install -r scripts/requirements.txt")

    method, path, n_path_args, body_idx = COMMANDS[cmd]

    path_args = sys.argv[2:2 + n_path_args]
    if len(path_args) < n_path_args:
        fail(f"Missing arguments. Usage: {usage_line(cmd)}")
    # URL-encode each path/query arg so a stray '?', '&', '/' in an id cannot alter the
    # request path or query (UUIDs / appIds are unreserved chars, so they are unchanged).
    path = path.format(*[quote(str(a), safe="") for a in path_args])

    body = None
    if body_idx is not None:
        if len(sys.argv) <= body_idx:
            fail(f"Missing JSON body. Usage: {usage_line(cmd)}")
        try:
            body = json.loads(sys.argv[body_idx])
        except json.JSONDecodeError as e:
            fail(f"Body is not valid JSON: {e}")

    headers = {"Content-Type": "application/json"}
    if TOKEN:
        headers["Authorization"] = f"Bearer {TOKEN}"

    try:
        r = requests.request(method, BASE.rstrip("/") + path, headers=headers, json=body, timeout=90)
    except requests.RequestException as e:
        fail(f"Request failed: {e.__class__.__name__}: {e}")

    try:
        data = r.json()
    except ValueError:
        data = r.text

    out = {"ok": r.ok, "status": r.status_code, "data": mask_tokens(data)}
    hint = response_hint(cmd, r.ok, r.status_code, data)
    if hint:
        out["hint"] = hint
    if cmd in SESSION_SAVING and r.ok and isinstance(data, dict) and data.get("token"):
        try:
            save_session(data)
            out["sessionSaved"] = str(SESSION_FILE)
        except OSError as e:
            out["sessionSaveError"] = str(e)
    print(json.dumps(out, ensure_ascii=False))


if __name__ == "__main__":
    main()
