"""Event contract, privacy guard and storage. Every event enters through Store.save()."""
import hashlib
import json
import re
import secrets
import sqlite3
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

# type -> (required fields, optional fields). Any other field is rejected.
CONTRACT = {
    "pull_request": (
        {"id", "author", "created_at", "lines_added", "lines_deleted", "files"},
        {"first_commit_at", "first_review_at", "approved_at", "merged_at",
         "commits_after_open", "reviewers", "is_revert", "is_hotfix"}),
    "deployment": ({"id", "deployed_at"}, {"is_hotfix"}),
    "incident": ({"id", "opened_at", "summary"}, {"resolved_at"}),
    "incident_link": ({"id", "verdict", "evidence"}, {"deployment_id"}),
    "pulse": ({"id", "submitted_at", "satisfaction", "focus"}, {"comment"}),
    "pulse_label": ({"id", "sentiment", "theme"}, set()),
    "judge": ({"id", "judged_at", "scope", "duplication", "noise", "tests"}, {"findings"}),
    "survival": ({"id", "as_of", "added", "survived"}, set()),
}
ENUMS = {
    "verdict": {"caused", "not_caused", "unclear"},
    "sentiment": {"positive", "neutral", "negative"},
    "theme": {"reviews", "focus", "tooling", "workload", "collaboration", "other"},
}
SCALES = {"satisfaction": 5, "focus": 5, "scope": 10, "duplication": 10, "noise": 10, "tests": 10}
FREE_TEXT = {"summary", "evidence", "comment", "findings"}

PII = [
    (re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+"), "[email]"),
    (re.compile(r"https?://\S+"), "[link]"),
    (re.compile(r"(?<!\w)@[\w.-]+"), "[person]"),
    # Phone-like runs of digits, but not ISO dates.
    (re.compile(r"(?<![\w-])(?!\d{4}-\d\d-\d\d)\+?\d(?:[ ().-]{0,2}\d){8,}"), "[phone]"),
]


def config():
    cfg = json.loads((ROOT / "config.json").read_text(encoding="utf-8"))
    local = ROOT / "config.local.json"
    if local.exists():
        cfg.update(json.loads(local.read_text(encoding="utf-8")))
    return cfg


def redact(value, names=()):
    """Mask personal data in a string, or in every string of a list or dict."""
    if isinstance(value, list):
        return [redact(v, names) for v in value]
    if isinstance(value, dict):
        return {k: redact(v, names) for k, v in value.items()}
    if not isinstance(value, str):
        return value
    for pattern, mask in PII:
        value = pattern.sub(mask, value)
    for name in names:
        value = re.sub(rf"\b{re.escape(name)}\b", "[person]", value, flags=re.I)
    return value


def when(text):
    parsed = datetime.fromisoformat(text)
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=timezone.utc)


def validate(event):
    kind = event.get("type")
    if kind not in CONTRACT:
        raise ValueError(f"unknown event type: {kind!r}")
    required, optional = CONTRACT[kind]
    fields = set(event) - {"type"}
    if missing := required - fields:
        raise ValueError(f"{kind}: missing {sorted(missing)}")
    if extra := fields - required - optional:
        raise ValueError(f"{kind}: fields not allowed {sorted(extra)}")
    for key, value in event.items():
        if (key.endswith("_at") or key == "as_of") and value is not None:
            when(value)
        if key in ENUMS and value not in ENUMS[key]:
            raise ValueError(f"{kind}: {key}={value!r}, expected one of {sorted(ENUMS[key])}")
        if key in SCALES and not (isinstance(value, (int, float)) and 1 <= value <= SCALES[key]):
            raise ValueError(f"{kind}: {key}={value!r}, expected 1 to {SCALES[key]}")


def pseudonym(person, key):
    if re.fullmatch(r"dev-[0-9a-f]{8}", person):
        return person
    return "dev-" + hashlib.sha256((key + person.lower()).encode()).hexdigest()[:8]


class Store:
    """One SQLite file per profile, so demo and live data can never mix."""

    def __init__(self, profile, folder=None):
        folder = Path(folder or ROOT / "data")
        folder.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(folder / f"{profile}.sqlite")
        self.db.execute("CREATE TABLE IF NOT EXISTS events "
                        "(type TEXT, id TEXT, payload TEXT, PRIMARY KEY (type, id))")
        self.names = config()["redact_names"]
        salt = folder / ".salt"
        if not salt.exists():
            salt.write_text(secrets.token_hex(16))
        self.key = salt.read_text()

    def save(self, events):
        rows = []
        for event in events:  # validate everything first: a batch is all or nothing
            validate(event)
            clean = dict(event)
            for field in FREE_TEXT & set(clean):
                clean[field] = redact(clean[field], self.names)
            if "author" in clean:
                clean["author"] = pseudonym(clean["author"], self.key)
            if "reviewers" in clean:
                clean["reviewers"] = [pseudonym(p, self.key) for p in clean["reviewers"]]
            rows.append((clean["type"], str(clean["id"]), json.dumps(clean)))
        with self.db:
            self.db.executemany("INSERT OR REPLACE INTO events VALUES (?, ?, ?)", rows)
        return len(rows)

    def load(self, kind):
        rows = self.db.execute("SELECT payload FROM events WHERE type = ? ORDER BY id", (kind,))
        return [json.loads(r[0]) for r in rows]

    def close(self):
        self.db.close()
