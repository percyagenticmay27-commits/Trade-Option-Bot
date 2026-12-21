"""Official Fed/BLS/BEA scheduled-event evidence."""

from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timezone, timedelta
from html.parser import HTMLParser
from typing import Any, Callable, Mapping, Sequence
from zoneinfo import ZoneInfo
from urllib.parse import urlparse


ET = ZoneInfo("America/New_York")
FED_URL = "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm"
BLS_URL = "https://www.bls.gov/schedule/news_release/bls.ics"
BEA_URL = "https://www.bea.gov/news/schedule"
MONTHS = {
    name: number
    for number, name in enumerate(
        ("January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"),
        1,
    )
}


class _Text(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        clean = " ".join(data.split())
        if clean:
            self.parts.append(clean)


def _text(payload: bytes) -> str:
    parser = _Text()
    parser.feed(payload.decode("utf-8", errors="strict"))
    return "\n".join(parser.parts)


def parse_bls_ics(payload: bytes, trade_date: date) -> list[Mapping[str, Any]]:
    text = payload.decode("utf-8", errors="strict").replace("\r\n ", "")
    if "BEGIN:VCALENDAR" not in text:
        raise ValueError("BLS calendar signature missing")
    events: list[Mapping[str, Any]] = []
    for block in re.findall(r"BEGIN:VEVENT(.*?)END:VEVENT", text, flags=re.S):
        fields: dict[str, str] = {}
        for line in block.splitlines():
            if ":" in line:
                key, value = line.split(":", 1)
                fields[key.split(";", 1)[0]] = value.strip()
        raw_time = fields.get("DTSTART", "")
        try:
            if raw_time.endswith("Z"):
                scheduled = datetime.strptime(raw_time, "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc).astimezone(ET)
            else:
                scheduled = datetime.strptime(raw_time, "%Y%m%dT%H%M%S").replace(tzinfo=ET)
        except ValueError:
            continue
        if scheduled.date() == trade_date:
            events.append({
                "source": "BLS",
                "kind": "ECONOMIC_RELEASE",
                "title": fields.get("SUMMARY", "BLS economic release"),
                "scheduled_at_et": scheduled.isoformat(),
                "url": fields.get("URL", BLS_URL),
            })
    return events


def parse_fomc_calendar(payload: bytes, trade_date: date) -> list[Mapping[str, Any]]:
    text = _text(payload)
    marker = f"{trade_date.year} FOMC Meetings"
    if marker not in text:
        raise ValueError("Federal Reserve calendar year missing")
    section = text.split(marker, 1)[1]
    section = re.split(r"\d{4} FOMC Meetings", section, maxsplit=1)[0]
    matches = re.findall(
        r"\b(" + "|".join(MONTHS) + r")\b\s+([0-9]{1,2})(?:-([0-9]{1,2}))?(\*)?",
        section,
    )
    if not matches:
        raise ValueError("Federal Reserve meeting entries missing")
    events: list[Mapping[str, Any]] = []
    for month_name, first, last, press_conference in matches:
        start, end = int(first), int(last or first)
        if MONTHS[month_name] == trade_date.month and trade_date.day == end:
            events.append({
                "source": "FEDERAL_RESERVE",
                "kind": "FOMC_RATE_DECISION",
                "title": f"FOMC meeting — {month_name} {start}-{end}, {trade_date.year}",
                "scheduled_at_et": datetime.combine(trade_date, time(14, 0), tzinfo=ET).isoformat(),
                "url": FED_URL,
            })
            if press_conference:
                events.append({"source": "FEDERAL_RESERVE", "kind": "FOMC_PRESS_CONFERENCE",
                               "title": "FOMC Chair press conference",
                               "scheduled_at_et": datetime.combine(trade_date, time(14, 30), tzinfo=ET).isoformat(),
                               "url": FED_URL})
    return events


def parse_bea_schedule(payload: bytes, trade_date: date) -> list[Mapping[str, Any]]:
    text = _text(payload)
    if "Release Schedule" not in text or f"Year {trade_date.year}" not in text:
        raise ValueError("BEA release schedule signature missing")
    month = next(name for name, number in MONTHS.items() if number == trade_date.month)
    pattern = re.compile(
        rf"{month}\s+{trade_date.day}\s+([0-9]{{1,2}}:[0-9]{{2}}\s+(?:AM|PM))\s+(.+?)(?=\n(?:{'|'.join(MONTHS)})\s+[0-9]|\Z)",
        flags=re.S,
    )
    events: list[Mapping[str, Any]] = []
    for clock, title_block in pattern.findall(text):
        scheduled_time = datetime.strptime(clock, "%I:%M %p").time()
        scheduled = datetime.combine(trade_date, scheduled_time, tzinfo=ET)
        title = " ".join(title_block.splitlines()).strip()
        events.append({
            "source": "BEA",
            "kind": "ECONOMIC_RELEASE",
            "title": title,
            "scheduled_at_et": scheduled.isoformat(),
            "url": BEA_URL,
        })
    return events


EVENT_POLICY = "VERIFIED_CPI_JOBS_FED_CHAIR_TOPIC_WINDOWS_V4"


def fed_chair_policy_topic(event: Mapping[str, Any]) -> bool:
    """Require an explicit topic in published calendar evidence, not speaker fame.

    Generic economic discussions and unknown topics are informational. Never
    infer a policy topic from related news or market expectations.
    """
    for field in ("title", "subject", "topic", "description"):
        text = str(event.get(field) or "").casefold()
        text = re.sub(r"[\u2010-\u2015]", "-", text)
        if re.search(r"\binflation\b|\binterest[\s-]+rates?\b|\bmonetary[\s-]+policy\b", text):
            return True
    return False

def is_blocking_scheduled_event(event: Mapping[str, Any]) -> bool:
    title = " ".join(str(event.get("title", "")).lower().split())
    if event.get("source") == "BLS":
        return title in {"employment situation", "consumer price index", "cpi"}
    if event.get("source") != "FEDERAL_RESERVE":
        return False
    # The FOMC Chair press conference is an explicit monetary-policy event.
    if event.get("kind") == "FOMC_PRESS_CONFERENCE":
        return True
    return event.get("kind") == "FED_CHAIR_EVENT" and fed_chair_policy_topic(event)


def apply_scheduled_event_policy(report: Mapping[str, Any]) -> Mapping[str, Any]:
    """Reclassify saved evidence without fetching news or altering scan archives."""
    from option_bot.symbol_events import apply_symbol_event_policy
    report = apply_symbol_event_policy(report)
    if "scheduled_events" not in report:
        return report
    all_events = report.get("scheduled_events_observed", report["scheduled_events"])
    events = [event for event in all_events if is_blocking_scheduled_event(event)]
    statuses = report.get("scheduled_source_status", {})
    unavailable = report.get("scheduled_calendar_status") != "AVAILABLE" or any(value != "AVAILABLE" for value in statuses.values())
    reasons = ["OFFICIAL_CALENDAR_UNAVAILABLE:" + name for name, value in statuses.items() if value != "AVAILABLE"]
    if unavailable and not reasons:
        reasons = ["SCHEDULED_EVENT_GATE_UNAVAILABLE"]
    result = {**report, "scheduled_event_policy": EVENT_POLICY,
              "scheduled_events_observed": all_events, "scheduled_events": events,
              "headline_policy": "INFORMATIONAL_ONLY_NO_TRADE_VETO"}
    # Headlines are retained for audit, but never determine trade eligibility.
    if not report.get("scan_as_of_et"):
        return {**result, "event_gate": "UNAVAILABLE" if unavailable else ("BLOCKED" if events else "CLEAR"),
                "reason_codes": reasons if unavailable else (["SCHEDULED_EVENT_TODAY"] if events else [])}
    now = datetime.fromisoformat(report["scan_as_of_et"])
    if now.tzinfo is None:
        raise ValueError("scan time must be timezone-aware")
    window = report.get("event_risk_window", {"before_minutes": 30, "after_minutes": 30})
    before, after = int(window["before_minutes"]), int(window["after_minutes"])
    if before < 0 or after < 0:
        raise ValueError("event window minutes must be nonnegative")
    blocks = []
    for event in events:
        host = urlparse(str(event.get("url", ""))).hostname or ""
        official = ((event.get("source") == "BLS" and (host == "bls.gov" or host.endswith(".bls.gov"))) or
                    (event.get("source") == "FEDERAL_RESERVE" and (host == "federalreserve.gov" or host.endswith(".federalreserve.gov"))))
        try:
            scheduled = datetime.fromisoformat(event["scheduled_at_et"])
            if not official or scheduled.tzinfo is None:
                raise ValueError("unverified event")
        except (KeyError, ValueError, TypeError):
            unavailable = True
            reasons.append("OFFICIAL_EVENT_UNVERIFIED:" + str(event.get("title", "UNKNOWN")))
            continue
        start, end = scheduled - timedelta(minutes=before), scheduled + timedelta(minutes=after)
        if start <= now <= end:
            event_type = ("FED_CHAIR_EVENT" if event["source"] == "FEDERAL_RESERVE" else
                          "JOBS_REPORT" if event["title"].lower().strip() == "employment situation" else "CPI_REPORT")
            blocks.append({"event_type": event_type, "official_event_name": event["title"],
                           "official_source_url": event["url"], "scheduled_at_et": scheduled.astimezone(ET).isoformat(),
                           "block_window_start_et": start.astimezone(ET).isoformat(),
                           "block_window_end_et": end.astimezone(ET).isoformat(),
                           "reason": "SCAN_WITHIN_VERIFIED_EVENT_RISK_WINDOW"})
    return {**result, "event_risk_window": window, "event_blocks": blocks,
            "event_gate": "UNAVAILABLE" if unavailable else ("BLOCKED" if blocks else "CLEAR"),
            "reason_codes": reasons if unavailable else (["VERIFIED_EVENT_RISK_WINDOW"] if blocks else [])}



@dataclass(frozen=True)
class OfficialCalendarSource:
    name: str
    url: str
    fetch_bytes: Callable[[str], bytes]
    parser: Callable[[bytes, date], Sequence[Mapping[str, Any]]]

    def fetch(self, trade_date: date) -> Sequence[Mapping[str, Any]]:
        return self.parser(self.fetch_bytes(self.url), trade_date)


def evaluate_scheduled_calendars(
    sources: Sequence[OfficialCalendarSource], trade_date: date
) -> Mapping[str, Any]:
    statuses: dict[str, str] = {}
    events: list[Mapping[str, Any]] = []
    for source in sources:
        try:
            events.extend(source.fetch(trade_date))
            statuses[source.name] = "AVAILABLE"
        except (ConnectionError, OSError, TimeoutError, UnicodeError, ValueError):
            statuses[source.name] = "UNAVAILABLE"
    unavailable = not sources or any(value != "AVAILABLE" for value in statuses.values())
    return {
        "status": "UNAVAILABLE" if unavailable else "AVAILABLE",
        "gate": "BLOCKED" if unavailable or any(is_blocking_scheduled_event(event) for event in events) else "CLEAR",
        "source_status": statuses,
        "events": sorted([event for event in events if is_blocking_scheduled_event(event)], key=lambda item: (str(item.get("scheduled_at_et")), str(item.get("title")))),
        "events_observed": sorted(events, key=lambda item: (str(item.get("scheduled_at_et")), str(item.get("title")))),
        "reason_codes": (
            ["SCHEDULED_EVENT_GATE_UNAVAILABLE"] if unavailable
            else (["SCHEDULED_EVENT_TODAY"] if any(is_blocking_scheduled_event(event) for event in events) else [])
        ),
    }

def fed_chair_calendar_url(trade_date: date) -> str:
    month = next(name.lower() for name, number in MONTHS.items() if number == trade_date.month)
    return f"https://www.federalreserve.gov/newsevents/{trade_date.year}-{month}.htm"

def parse_fed_chair_calendar(payload: bytes, trade_date: date) -> list[Mapping[str, Any]]:
    """Read role-labelled Chair events from the official monthly no-JS calendar."""
    html = payload.decode("utf-8", errors="strict")
    month = next(name for name, number in MONTHS.items() if number == trade_date.month)
    if f"{month} {trade_date.year}" not in _text(payload):
        raise ValueError("Federal Reserve monthly calendar signature missing")
    events = []
    for block in re.split(r'<div\s+class=["\']panel-body["\']>', html)[1:]:
        time_match = re.search(r'<div\s+class=["\']col-xs-2["\']>(.*?)</div>', block, re.S)
        title_match = re.search(r'<div\s+class=["\']col-xs-7["\']>(.*?)</div>', block, re.S)
        day_match = re.search(r'<div\s+class=["\']col-xs-3["\']>\s*<p>\s*([0-9]{1,2})\s*</p>', block, re.S)
        if not (time_match and title_match and day_match) or int(day_match[1]) != trade_date.day:
            continue
        title = _text(title_match[1].encode())
        if not re.search(r"(?:Speech|Discussion|Testimony)\s*-\s*(?:Chairman|Chair)\b", title, re.I):
            continue
        clock = _text(time_match[1].encode()).strip().lower().replace("a.m.", "AM").replace("p.m.", "PM")
        scheduled = datetime.combine(trade_date, datetime.strptime(clock, "%I:%M %p").time(), tzinfo=ET)
        events.append({"source":"FEDERAL_RESERVE","kind":"FED_CHAIR_EVENT",
            "title":" ".join(title.split()), "scheduled_at_et":scheduled.isoformat(),
            "url":fed_chair_calendar_url(trade_date)})
    return events
