import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parent.parent
sys.path[:0] = [str(ROOT / "scripts"), str(ROOT / "hooks")]
import guard_mcp
import reconcile


class Guard(unittest.TestCase):
    call = {"tool_name": "mcp__msgraph__list-messages", "tool_use_id": "t1",
            "tool_response": [{"type": "text", "text": '{"displayName": "Ana Ruiz", "body": "ask ana@x.com"}'}]}

    def test_surveys_are_masked_before_claude_sees_them(self):
        shown = guard_mcp.handle(self.call)["hookSpecificOutput"]["updatedToolOutput"]
        self.assertEqual(shown[0]["type"], "text")
        self.assertNotIn("Ana", str(shown))
        self.assertNotIn("ana@x.com", str(shown))

    def test_masks_identity_in_escaped_json(self):
        call = {**self.call, "tool_response": {"content": [{"type": "text", "text": '{\\"mail\\": \\"ana\\"}'}]}}
        self.assertNotIn("ana", str(guard_mcp.handle(call)))

    def test_if_the_filter_fails_claude_sees_nothing(self):
        with patch.object(guard_mcp, "mask", side_effect=RuntimeError):
            self.assertNotIn("Ana", str(guard_mcp.handle(self.call)))


class Reconcile(unittest.TestCase):
    raw = '{"pullRequestId": 412, "creationDate": "2026-06-01T08:30:00.1234567Z"}'

    def test_exact_copy_passes(self):
        event = {"type": "pull_request", "id": "412", "created_at": "2026-06-01T08:30:00.1234567Z"}
        self.assertEqual(reconcile.unmatched([event], self.raw), [])

    def test_changed_date_or_id_is_caught(self):
        event = {"type": "pull_request", "id": "41", "created_at": "2026-06-01T09:30:00Z"}
        self.assertEqual(len(reconcile.unmatched([event], self.raw)), 2)


if __name__ == "__main__":
    unittest.main()
