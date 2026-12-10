"""Write what the agents need to classify, already redacted, to work/to_classify.json."""
import argparse
import json
from datetime import timedelta

from events import ROOT, Store, config, when


def pending(store, cfg):
    links = {e["id"] for e in store.load("incident_link")}
    labels = {e["id"] for e in store.load("pulse_label")}
    deployments = store.load("deployment")
    reach = timedelta(hours=cfg["hotfix_window_hours"])
    incidents = []
    for inc in store.load("incident"):
        if inc["id"] not in links:
            opened = when(inc["opened_at"])
            near = [d for d in deployments if timedelta(0) <= opened - when(d["deployed_at"]) <= reach]
            incidents.append({**inc, "candidate_deployments": near})
    pulses = [p for p in store.load("pulse") if p.get("comment")]
    comments = [{"id": p["id"], "comment": p["comment"]} for p in pulses if p["id"] not in labels]
    if len(pulses) < cfg["min_pulse_responses"]:
        comments = []  # a very small group is identifiable even without names
    return {"incidents": incidents, "pulse_comments": comments}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--profile", choices=["demo", "live"], required=True)
    result = pending(Store(ap.parse_args().profile), config())
    out = ROOT / "work" / "to_classify.json"
    out.parent.mkdir(exist_ok=True)
    out.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"{len(result['incidents'])} incidents, {len(result['pulse_comments'])} comments -> {out}")


if __name__ == "__main__":
    main()
