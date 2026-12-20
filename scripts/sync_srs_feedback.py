#!/usr/bin/env python3
"""
Merge learner SRS & progress feedback exported from index.html into plan/progress-log.json,
then rebuild plan/dashboard-data.js.

Usage:
  python3 scripts/sync_srs_feedback.py                          # reads plan/learner-feedback.json
  python3 scripts/sync_srs_feedback.py path/to/feedback.json    # reads specified file
  python3 scripts/sync_srs_feedback.py --stdin                  # reads JSON from stdin
"""
from __future__ import annotations

import json
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
PROGRESS_PATH = ROOT / "plan" / "progress-log.json"
DEFAULT_FEEDBACK = ROOT / "plan" / "learner-feedback.json"
BUILD_SCRIPT = ROOT / "scripts" / "build_dashboard_data.py"

VALID_RATINGS = {"got", "shaky", "forgot", None}


def parse_iso(ts: str | None) -> datetime | None:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(str(ts).replace("Z", "+00:00"))
    except ValueError:
        return None


def load_feedback(argv: list[str]) -> dict:
    if len(argv) > 1 and argv[1] == "--stdin":
        raw = sys.stdin.read()
    else:
        path = Path(argv[1]) if len(argv) > 1 else DEFAULT_FEEDBACK
        if not path.exists():
            print(f"ERROR: Feedback file not found: {path}", file=sys.stderr)
            sys.exit(1)
        raw = path.read_text(encoding="utf-8")
    data = json.loads(raw)
    if not isinstance(data, dict) or data.get("schema") != "oral_english_feedback_v1":
        print("ERROR: Expected JSON with schema == 'oral_english_feedback_v1'", file=sys.stderr)
        sys.exit(1)
    return data


def main() -> None:
    fb = load_feedback(sys.argv)
    progress = json.loads(PROGRESS_PATH.read_text(encoding="utf-8"))

    incoming_chunks = fb.get("chunks", {})
    if isinstance(incoming_chunks, list):
        # Support either dict keyed by chunk text/id or list of objects
        by_chunk = {str(x.get("chunk", "")).strip().lower(): x for x in incoming_chunks if x.get("chunk")}
    elif isinstance(incoming_chunks, dict):
        by_chunk = {}
        for k, v in incoming_chunks.items():
            if not isinstance(v, dict):
                continue
            cname = str(v.get("chunk") or k).strip().lower()
            by_chunk[cname] = v
    else:
        by_chunk = {}

    updated_count = 0
    skipped_older = 0
    weak_list: list[tuple[int, str, str, int]] = []

    for item in progress.get("srs_chunk_bank", []):
        key = str(item.get("chunk", "")).strip().lower()
        inc = by_chunk.get(key)
        if inc:
            inc_ts = parse_iso(inc.get("lastReviewed") or inc.get("last_reviewed"))
            cur_ts = parse_iso(item.get("last_reviewed"))
            inc_reviews = int(inc.get("reviews", 0))
            is_stale = bool(cur_ts and (not inc_ts or inc_ts < cur_ts))
            is_unreviewed_snapshot = (cur_ts is None and inc_ts is None and inc_reviews == 0)

            if is_stale:
                skipped_older += 1
                # Still merge explicit bookmark flags safely without regressing stage/dates
                if inc.get("bookmarked"):
                    item["bookmarked"] = True
            elif is_unreviewed_snapshot:
                if "bookmarked" in inc and inc["bookmarked"]:
                    item["bookmarked"] = True
            else:
                rating = inc.get("lastRating", inc.get("last_rating"))
                if rating not in VALID_RATINGS:
                    rating = None
                if inc.get("nextReview") or inc.get("next_review"):
                    item["next_review"] = str(inc.get("nextReview") or inc.get("next_review"))[:10]
                if "stage" in inc and isinstance(inc["stage"], (int, float)):
                    item["stage"] = max(1, min(5, int(inc["stage"])))
                if rating is not None:
                    item["last_rating"] = rating
                if inc.get("lastReviewed") or inc.get("last_reviewed"):
                    item["last_reviewed"] = str(inc.get("lastReviewed") or inc.get("last_reviewed"))
                if "lapses" in inc:
                    item["lapses"] = max(int(item.get("lapses", 0)), int(inc["lapses"]))
                if "reviews" in inc:
                    item["reviews"] = max(int(item.get("reviews", 0)), inc_reviews)
                if "bookmarked" in inc:
                    item["bookmarked"] = bool(inc["bookmarked"])
                updated_count += 1

        rating_now = item.get("last_rating")
        lapses_now = int(item.get("lapses", 0))
        bmk_now = bool(item.get("bookmarked", False))
        if rating_now in ("forgot", "shaky") or lapses_now > 0 or bmk_now:
            urgency = (30 if rating_now == "forgot" else 20 if rating_now == "shaky" else 5) + lapses_now * 5 + (8 if bmk_now else 0)
            weak_list.append((urgency, item["chunk"], rating_now or "bookmarked", lapses_now))

    weak_list.sort(key=lambda x: (-x[0], x[1]))

    existing_tel = progress.get("learner_telemetry") or {}
    merged_completed = sorted(
        set(existing_tel.get("completed_lessons", [])) | set(fb.get("completedLessons", []))
    )
    recent_sentences = fb.get("recentPersonalSentences") or existing_tel.get("recent_personal_sentences", [])

    progress["schema_version"] = 2
    progress["learner_telemetry"] = {
        "last_synced": fb.get("exportedAt") or datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "completed_lessons": merged_completed,
        "weak_chunks": [
            {"chunk": c, "status": st, "lapses": lp} for _, c, st, lp in weak_list[:15]
        ],
        "review_sessions": max(int(existing_tel.get("review_sessions", 0)), int(fb.get("reviewSessions", 0))),
        "streak_days": max(int(existing_tel.get("streak_days", 0)), int(fb.get("streakDays", 0))),
        "recent_personal_sentences": recent_sentences[:9],
    }

    PROGRESS_PATH.write_text(json.dumps(progress, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Synced feedback into {PROGRESS_PATH.relative_to(ROOT)}: {updated_count} chunks updated ({skipped_older} older skipped).")
    print(f"Priority weak chunks tracked ({len(progress['learner_telemetry']['weak_chunks'])}):")
    for w in progress["learner_telemetry"]["weak_chunks"][:8]:
        print(f"  - {w['chunk']} [{w['status']}, lapses={w['lapses']}]")

    subprocess.run([sys.executable, str(BUILD_SCRIPT)], check=True)


if __name__ == "__main__":
    main()
