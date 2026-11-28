#!/usr/bin/env python3
"""Render Cursor activity from the public profile without credentials or dependencies."""

import argparse
import calendar
from datetime import date, datetime, timedelta
from decimal import Decimal
from html.parser import HTMLParser
import json
from pathlib import Path
import re
from shutil import copy2
from tempfile import TemporaryDirectory
from urllib.request import Request, urlopen
from zoneinfo import ZoneInfo

from activity_card import heatmap_start, render_heatmap, render_summary

PROFILE_HANDLE = "insterest"
PROFILE_URL = f"https://cursor.com/@{PROFILE_HANDLE}"
ROOT = Path(__file__).resolve().parents[1]
LABEL = re.compile(
    r"(?:(\d+(?:\.\d+)?)([KMB]?) tokens on )?"
    r"([A-Za-z]{3}) (\d{1,2}), (\d{4})"
)
MONTHS = {name: index for index, name in enumerate(calendar.month_abbr) if name}
MULTIPLIERS = {"": 1, "K": 1_000, "M": 1_000_000, "B": 1_000_000_000}
NEXT_FRAME = "self.__next_f.push("


class ActivityParser(HTMLParser):
    def __init__(self):
        super().__init__()
        self.days = {}
        self.tolerances = {}
        self.frames = []
        self.in_script = False

    def handle_starttag(self, tag, attrs):
        if tag == "script":
            self.in_script = True
        attrs = dict(attrs)
        if attrs.get("data-tooltip-id") != "profile-activity-tooltip":
            return
        label = attrs.get("data-tooltip-content", "")
        match = LABEL.fullmatch(label)
        if not match or match[3] not in MONTHS:
            raise ValueError("Unrecognized Cursor activity label")
        number, unit, month, day, year = match.groups()
        day = date(int(year), MONTHS[month], int(day))
        if day in self.days:
            raise ValueError(f"Duplicate activity date: {day}")
        tokens = 0
        tolerance = 0
        if number:
            step = Decimal(10) ** Decimal(number).as_tuple().exponent * MULTIPLIERS[unit]
            tokens = round(Decimal(number) * MULTIPLIERS[unit])
            tolerance = step / 2
        self.days[day] = {"date": day.isoformat(), "tokensApprox": tokens, "label": label}
        self.tolerances[day] = tolerance

    def handle_endtag(self, tag):
        if tag == "script":
            self.in_script = False

    def handle_data(self, data):
        if self.in_script and data.startswith(NEXT_FRAME):
            frame = json.loads(data[len(NEXT_FRAME):].removesuffix(")"))
            if frame[0] == 1:
                self.frames.append(frame[1])

    def public_profile(self):
        profiles = []
        for row in "".join(self.frames).split("\n"):
            if '"activityCounts"' not in row or '"profile"' not in row:
                continue
            record = json.loads(row.split(":", 1)[1])
            if isinstance(record, list) and len(record) == 4 and isinstance(record[3], dict):
                profile = record[3].get("profile")
                if isinstance(profile, dict) and profile.get("handle") == PROFILE_HANDLE:
                    profiles.append(profile)
        if len(profiles) != 1 or profiles[0].get("visibility") != "PUBLIC" or profiles[0].get("viewedAs") != "external":
            raise ValueError("Missing unambiguous public Cursor activity data")
        return profiles[0]


def nonnegative_integer(value):
    if type(value) is not int or value < 0:
        raise ValueError("Invalid Cursor activity count")
    return value


def activity_date(value):
    if not isinstance(value, str):
        raise ValueError("Invalid Cursor activity date")
    day = date.fromisoformat(value)
    if day.isoformat() != value:
        raise ValueError("Invalid Cursor activity date")
    return day


def parse_activity(source, as_of):
    parser = ActivityParser()
    parser.feed(source)
    parser.close()
    first, next_year = date(as_of.year, 1, 1), date(as_of.year + 1, 1, 1)
    expected = {first + timedelta(days=offset) for offset in range((next_year - first).days)}
    if set(parser.days) != expected:
        raise ValueError("Missing or unexpected dates in the public Cursor calendar")

    profile = parser.public_profile()
    records = profile.get("activityCounts")
    if not isinstance(records, list):
        raise ValueError("Missing exact counts in the public Cursor calendar")
    exact = {}
    for record in records:
        day = activity_date(record["date"])
        if day not in expected or day in exact:
            raise ValueError(f"Unexpected or duplicate activity date: {day}")
        exact[day] = nonnegative_integer(record["count"])
    for day, row in parser.days.items():
        tokens = exact.get(day, 0)
        if day > as_of and tokens:
            raise ValueError("Unexpected usage on a future date")
        if abs(row["tokensApprox"] - tokens) > parser.tolerances[day]:
            raise ValueError(f"Exact Cursor activity and tooltip disagree for {day}")
        row["tokens"] = tokens

    stats = profile["stats"]
    summary = {
        "longestAgentSeconds": nonnegative_integer(stats["longestAgentSeconds"]),
        "longestStreakDays": nonnegative_integer(stats["longestStreak"]),
        "currentStreakDays": nonnegative_integer(stats["currentStreak"]),
    }
    return [parser.days[day] for day in sorted(expected) if day <= as_of], summary


def fetch_activity(as_of):
    request = Request(PROFILE_URL, headers={"User-Agent": "orange-gi-cursor-heatmap/1.0"})
    with urlopen(request, timeout=45) as response:
        if response.status != 200 or response.url.rstrip("/") != PROFILE_URL:
            raise ValueError("Cursor did not return the public profile")
        source = response.read(5_000_001)
    if len(source) > 5_000_000:
        raise ValueError("Unexpectedly large profile response")
    return parse_activity(source.decode("utf-8"), as_of)


def read_history(previous, year, as_of, days):
    if previous is None:
        return []
    saved_year = previous["year"]
    saved_date = activity_date(previous["asOf"])
    if saved_date.year != saved_year or saved_date > as_of:
        raise ValueError("Published Cursor data is newer than this refresh or has an invalid year")

    saved_days = previous["days"]
    if saved_year == year:
        current = {row["date"]: row["tokens"] for row in days}
        for row in saved_days:
            count = nonnegative_integer(row["tokens"] if "tokens" in row else row["tokensApprox"])
            if count and not current.get(row["date"]):
                raise ValueError(f"Cursor activity no longer includes a published active date: {row['date']}")

    history = {}
    saved_rows = previous.get("heatmap", {}).get("priorYearDays", []) + saved_days
    for row in saved_rows:
        day = activity_date(row["date"])
        if day > saved_date:
            raise ValueError("Published Cursor data contains a future date")
        if day.year != year - 1:
            continue
        if day in history:
            raise ValueError(f"Published Cursor data duplicates {day}")
        saved = {"date": day.isoformat(), "tokensApprox": nonnegative_integer(row["tokensApprox"])}
        if "tokens" in row:
            saved["tokens"] = nonnegative_integer(row["tokens"])
        if "label" in row:
            saved["label"] = row["label"]
        history[day] = saved
    return [history[day] for day in sorted(history)]


def assemble_data(days, stats, as_of, previous):
    counts = [row["tokens"] for row in days]
    summary = {
        "tokens": sum(counts),
        "peakDailyTokens": max(counts),
        "activeDays": sum(value > 0 for value in counts),
        **stats,
        "tokensApprox": sum(row["tokensApprox"] for row in days),
        "peakDailyTokensApprox": max(row["tokensApprox"] for row in days),
    }
    return {
        "source": PROFILE_URL,
        "year": as_of.year,
        "asOf": as_of.isoformat(),
        "note": ("Year totals and peak use exact counts supplied by the public Cursor profile. "
                 "The longest agent and streak metrics come directly from its public profile stats. "
                 "Days with tokensApprox only come from rounded public calendar labels."),
        "summary": summary,
        "days": days,
        "heatmap": {"startDate": heatmap_start(as_of).isoformat(), "endDate": as_of.isoformat(),
                    "priorYearDays": read_history(previous, as_of.year, as_of, days)},
    }


def render_artifacts(data, end):
    days = {}
    approximate = set()
    for row in data["heatmap"]["priorYearDays"] + data["days"]:
        day = activity_date(row["date"])
        if "tokens" in row:
            days[day] = row["tokens"]
        else:
            days[day] = row["tokensApprox"]
            approximate.add(day)
    summary = data["summary"]
    return {
        "cursor-activity.json": json.dumps(data, ensure_ascii=False, indent=2) + "\n",
        "cursor-summary.svg": render_summary(summary, provider="Cursor"),
        "cursor-summary-mobile.svg": render_summary(summary, provider="Cursor", mobile=True),
        "cursor-heatmap.svg": render_heatmap(days, end, provider="Cursor", approximate_days=approximate),
        "cursor-heatmap-mobile.svg": render_heatmap(days, end, provider="Cursor", mobile=True,
                                                   approximate_days=approximate),
    }


def publish(output, contents):
    output.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".cursor-activity-", dir=output) as directory:
        staging = Path(directory)
        originals = staging / "originals"
        originals.mkdir()
        for name, content in contents.items():
            (staging / name).write_text(content, encoding="utf-8")
            if (output / name).exists():
                copy2(output / name, originals / name)
        replaced = []
        try:
            for name in contents:
                (staging / name).replace(output / name)
                replaced.append(name)
        except OSError:
            for name in reversed(replaced):
                original = originals / name
                if original.exists():
                    original.replace(output / name)
                else:
                    (output / name).unlink()
            raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    today = datetime.now(ZoneInfo("Asia/Shanghai")).date()
    parser.add_argument("--as-of", type=activity_date, default=today)
    parser.add_argument("--output-dir", type=Path, default=ROOT / "assets")
    args = parser.parse_args()
    if args.as_of > today:
        parser.error("--as-of cannot be a future date")
    previous_path = args.output_dir / "cursor-activity.json"
    previous = json.loads(previous_path.read_text(encoding="utf-8")) if previous_path.exists() else None
    days, stats = fetch_activity(args.as_of)
    data = assemble_data(days, stats, args.as_of, previous)
    publish(args.output_dir, render_artifacts(data, args.as_of))
    summary = data["summary"]
    print(f"Updated {args.as_of}: {summary['tokens']:,} tokens this year, {summary['activeDays']} active days")


if __name__ == "__main__":
    main()
