#!/usr/bin/env python3
"""Render the profile overview from the two published activity snapshots."""

import argparse
from datetime import date, timedelta
import json
from pathlib import Path
from tempfile import TemporaryDirectory

from activity_card import render_combined_summary

ASSETS = Path(__file__).resolve().parents[1] / "assets"
OUTPUTS = {"activity-summary.svg": False, "activity-summary-mobile.svg": True}


def iso_date(value):
    if not isinstance(value, str):
        raise ValueError("Invalid activity date")
    day = date.fromisoformat(value)
    if day.isoformat() != value:
        raise ValueError("Invalid activity date")
    return day


def nonnegative_integer(value):
    if type(value) is not int or value < 0:
        raise ValueError("Invalid activity count or duration")
    return value


def annual_days(snapshot, start, end, *, cursor=False):
    """Select reported counts. An archive must cover the whole selected interval."""
    archived = snapshot["year"] != end.year
    rows = snapshot.get("heatmap", {}).get("priorYearDays", []) if archived else snapshot["days"]
    counts = {}
    approximate = False
    for row in rows:
        day = iso_date(row["date"])
        if not start <= day <= end:
            continue
        if day in counts:
            raise ValueError(f"Duplicate daily activity on {day}")
        fallback = cursor and "tokens" not in row
        count = nonnegative_integer(row["tokensApprox"] if fallback else row["tokens"])
        counts[day] = count
        approximate |= fallback and count > 0
    if archived and len(counts) != (end - start).days + 1:
        # Codex's rolling archive may omit early months. Sparse rows cannot prove full-year retention.
        return None
    return counts, approximate


def combined_statistics(codex, cursor):
    codex_end = iso_date(codex["coverage"]["lastReportedDate"])
    cursor_end = iso_date(cursor["asOf"])
    if codex_end.year != codex["year"] or cursor_end.year != cursor["year"]:
        raise ValueError("Activity cutoff falls outside its snapshot year")
    end = min(codex_end, cursor_end)
    start = date(end.year, 1, 1)
    codex_days = annual_days(codex, start, end)
    cursor_days = annual_days(cursor, start, end, cursor=True)
    if codex_days is None or cursor_days is None:
        return None
    codex_counts, _ = codex_days
    cursor_counts, approximate = cursor_days
    daily_totals = {
        day: sum(counts[day] for counts in (codex_counts, cursor_counts) if day in counts)
        for day in codex_counts.keys() | cursor_counts.keys()
    }
    longest = current = 0
    for offset in range((end - start).days + 1):
        day = start + timedelta(days=offset)
        current = current + 1 if daily_totals.get(day, 0) > 0 else 0
        longest = max(longest, current)

    durations = (
        codex["summary"]["official"].get("longestRunningTurnSec"),
        cursor["summary"].get("longestAgentSeconds"),
    )
    return {
        "tokens": sum(daily_totals.values()),
        "peakDailyTokens": max(daily_totals.values(), default=0),
        "longestTaskSeconds": max((nonnegative_integer(value) for value in durations if value is not None), default=None),
        "longestStreakDays": longest,
        "currentStreakDays": current,
    }, end, approximate


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--assets-dir", type=Path, default=ASSETS, help="Read snapshots and write overview SVGs here")
    args = parser.parse_args()
    assets = args.assets_dir
    codex = json.loads((assets / "codex-activity.json").read_text(encoding="utf-8"))
    cursor = json.loads((assets / "cursor-activity.json").read_text(encoding="utf-8"))
    result = combined_statistics(codex, cursor)
    if result is None:
        if all((assets / name).is_file() for name in OUTPUTS):
            print("Prior-year daily coverage is incomplete; keeping the published overview.")
            return
        raise ValueError("Prior-year daily coverage is incomplete and there is no complete published overview to retain")
    summary, end, approximate = result
    with TemporaryDirectory(dir=assets, prefix=".activity-summary-") as staging:
        staging = Path(staging)
        for name, mobile in OUTPUTS.items():
            svg = render_combined_summary(summary, end=end, approximate=approximate, mobile=mobile)
            (staging / name).write_text(svg, encoding="utf-8")
        for name in OUTPUTS:
            (staging / name).replace(assets / name)
    print(f"Updated combined overview through {end}: {summary['tokens']:,} reported tokens")


if __name__ == "__main__":
    main()
