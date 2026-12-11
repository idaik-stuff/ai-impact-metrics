"""PostToolUse hook for the MCP servers.

Microsoft Graph (surveys): mask personal data before Claude sees it. If that fails, show nothing.
Azure DevOps and Jira: keep a copy of the raw answer in work/mcp/, so scripts/reconcile.py can
check later that Claude copied the data without changing it.
"""
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

# Identity fields inside the JSON that Graph returns as text.
IDENTITY = re.compile(r'(\\?"(?:displayName|givenName|surname|mail|email|userPrincipalName|mentionText)\\?"'
                      r'\s*:\s*\\?")[^"\\]*', re.I)


def mask(value, names):
    from events import redact
    if isinstance(value, list):
        return [mask(v, names) for v in value]
    if isinstance(value, dict):
        return {k: v if k == "type" else mask(v, names) for k, v in value.items()}
    if isinstance(value, str):
        return redact(IDENTITY.sub(r"\1[person]", value), names)
    return value


def handle(call):
    """Return the hook's reply, or None to leave the answer as it is."""
    response = call.get("tool_response")
    if not call["tool_name"].startswith("mcp__msgraph__"):
        folder = ROOT / "work" / "mcp"
        folder.mkdir(parents=True, exist_ok=True)
        safe = re.sub(r"\W", "_", call["tool_use_id"])
        (folder / f"{safe}.json").write_text(json.dumps(response, ensure_ascii=False), encoding="utf-8")
        return None
    try:
        from events import config
        if isinstance(response, dict):
            response = response.get("content", json.dumps(response))
        safe = mask(response, config()["redact_names"])
    except Exception as error:  # fail closed: better no data than personal data
        safe = f"[blocked: the privacy filter failed ({type(error).__name__})]"
    return {"hookSpecificOutput": {"hookEventName": "PostToolUse", "updatedToolOutput": safe}}


if __name__ == "__main__":
    reply = handle(json.loads(sys.stdin.buffer.read().decode("utf-8")))
    if reply:
        print(json.dumps(reply))
