#!/usr/bin/env python3
"""ClawDigest — DevOps job-search morning digest builder.

Reads a folder of recruiter-email files (.eml / .txt / .md), extracts the
role title, client, location and rate from each one, deduplicates the same
role pitched by multiple recruiters, flags offers below a W2 hourly floor
and off-track (QA / testing) roles, and writes a ranked Markdown digest.

Standard library only. No network access. Deterministic output.

Usage:
    python3 clawdigest.py --inbox sample-inbox --out output/morning-digest.md \
        --state output/clawdigest-state.json --floor 70
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

DEFAULT_FLOOR = 70.0  # USD per hour, W2
HOURS_PER_YEAR = 2080

OFF_TRACK_KEYWORDS = (
    "qa",
    "quality assurance",
    "sdet",
    "test engineer",
    "testing engineer",
    "automation tester",
    "test automation",
)

# ---------------------------------------------------------------------------
# Data model
# ---------------------------------------------------------------------------


@dataclass
class Lead:
    source_file: str
    recruiter: str = "Unknown recruiter"
    firm: str = ""
    subject: str = ""
    role: str = "Unknown role"
    client: str = "Unknown client"
    location: str = ""
    rate_hourly: float | None = None
    rate_raw: str = ""
    is_new: bool = False
    duplicate_of: str = ""  # recruiter/firm label of the canonical pitch

    @property
    def item_id(self) -> str:
        raw = f"{self.recruiter}|{self.subject}|{self.role}|{self.client}"
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]

    @property
    def label(self) -> str:
        who = self.recruiter
        if self.firm:
            who += f" ({self.firm})"
        return who


# ---------------------------------------------------------------------------
# Parsing
# ---------------------------------------------------------------------------

HEADER_RE = re.compile(r"^([A-Za-z-]+):\s*(.*)$")
LABELED_RE = {
    "role": re.compile(r"^\s*(?:role|title|position)\s*:\s*(.+)$", re.I | re.M),
    "client": re.compile(r"^\s*client\s*:\s*(.+)$", re.I | re.M),
    "location": re.compile(r"^\s*location\s*:\s*(.+)$", re.I | re.M),
    "rate": re.compile(r"^\s*rate\s*:\s*(.+)$", re.I | re.M),
}

HOURLY_RE = re.compile(
    r"\$\s?(\d{2,3}(?:\.\d{1,2})?)\s*(?:/|per\s+)(?:hr|hour)\b", re.I
)
ANNUAL_RE = re.compile(
    r"\$\s?(\d{3}(?:,\d{3})+|\d{5,6})\s*(?:/|per\s+)?(?:yr|year|annum|salary)?\b",
    re.I,
)


def parse_email_text(text: str) -> dict:
    """Split a plain-text email file into headers + body."""
    headers: dict[str, str] = {}
    lines = text.splitlines()
    body_start = 0
    for i, line in enumerate(lines):
        if line.strip() == "":
            body_start = i + 1
            break
        m = HEADER_RE.match(line)
        if m:
            headers[m.group(1).lower()] = m.group(2).strip()
        else:
            body_start = i
            break
    return {"headers": headers, "body": "\n".join(lines[body_start:])}


def split_name_firm(from_header: str) -> tuple[str, str]:
    """'Marcus Bell (HarborPoint Talent) <a@b>' -> ('Marcus Bell', 'HarborPoint Talent')."""
    name = re.sub(r"<[^>]*>", "", from_header).strip()
    firm = ""
    m = re.search(r"\(([^)]+)\)", name)
    if m:
        firm = m.group(1).strip()
        name = name.replace(m.group(0), "").strip()
    if not name:
        m2 = re.search(r"[\w.+-]+@([\w-]+)\.", from_header)
        name = m2.group(1).replace("-", " ").title() if m2 else "Unknown recruiter"
    return name, firm


def parse_rate(text: str) -> tuple[float | None, str]:
    """Return (hourly_equivalent, raw_string) for the first rate found."""
    m = HOURLY_RE.search(text)
    if m:
        return float(m.group(1)), m.group(0).strip()
    m = ANNUAL_RE.search(text)
    if m:
        annual = float(m.group(1).replace(",", ""))
        if annual >= 40000:  # sanity: treat as a yearly salary
            return round(annual / HOURS_PER_YEAR, 2), m.group(0).strip()
    return None, ""


def extract_lead(path: Path) -> Lead:
    text = path.read_text(encoding="utf-8", errors="replace")
    parsed = parse_email_text(text)
    headers, body = parsed["headers"], parsed["body"]
    full = text

    recruiter, firm = split_name_firm(headers.get("from", ""))
    lead = Lead(
        source_file=path.name,
        recruiter=recruiter,
        firm=firm,
        subject=headers.get("subject", ""),
    )

    for key, rx in LABELED_RE.items():
        m = rx.search(body)
        if m:
            value = m.group(1).strip()
            if key == "role":
                lead.role = value
            elif key == "client":
                lead.client = value
            elif key == "location":
                lead.location = value
            elif key == "rate":
                lead.rate_raw = value

    # Fallbacks: subject line often carries role + client.
    if lead.role == "Unknown role" and lead.subject:
        subj = re.split(r"\s+[—–-]\s+", lead.subject)
        if subj and subj[0].strip():
            lead.role = subj[0].strip()

    rate, raw = parse_rate(lead.rate_raw or full)
    lead.rate_hourly = rate
    if raw and not lead.rate_raw:
        lead.rate_raw = raw
    return lead


# ---------------------------------------------------------------------------
# Classification
# ---------------------------------------------------------------------------


def is_off_track(role: str) -> bool:
    r = f" {role.lower()} "
    return any(kw in r for kw in OFF_TRACK_KEYWORDS)


def dedupe_key(lead: Lead) -> str:
    role = re.sub(r"\b(senior|sr\.?|lead|principal)\b", "", lead.role.lower())
    role = re.sub(r"[^a-z0-9]+", " ", role).strip()
    client = re.sub(r"[^a-z0-9]+", " ", lead.client.lower()).strip()
    return f"{role}::{client}"


@dataclass
class Buckets:
    reply: list[Lead] = field(default_factory=list)
    below_floor: list[Lead] = field(default_factory=list)
    duplicates: list[Lead] = field(default_factory=list)
    off_track: list[Lead] = field(default_factory=list)


def classify(leads: list[Lead], floor: float) -> Buckets:
    buckets = Buckets()
    groups: dict[str, list[Lead]] = {}
    on_track: list[Lead] = []

    for lead in leads:
        if is_off_track(lead.role):
            buckets.off_track.append(lead)
        else:
            on_track.append(lead)
            groups.setdefault(dedupe_key(lead), []).append(lead)

    for group in groups.values():
        # Canonical pitch = highest stated rate (unstated rate counts as -1).
        ordered = sorted(
            group, key=lambda l: (l.rate_hourly is not None, l.rate_hourly or 0),
            reverse=True,
        )
        canonical = ordered[0]
        for dup in ordered[1:]:
            dup.duplicate_of = canonical.label
            buckets.duplicates.append(dup)
        if canonical.rate_hourly is not None and canonical.rate_hourly < floor:
            buckets.below_floor.append(canonical)
        else:
            buckets.reply.append(canonical)

    buckets.reply.sort(
        key=lambda l: (l.rate_hourly is not None, l.rate_hourly or 0), reverse=True
    )
    buckets.below_floor.sort(key=lambda l: l.rate_hourly or 0, reverse=True)
    buckets.duplicates.sort(key=lambda l: l.role)
    buckets.off_track.sort(key=lambda l: l.role)
    return buckets


# ---------------------------------------------------------------------------
# Digest rendering
# ---------------------------------------------------------------------------


def fmt_rate(lead: Lead) -> str:
    if lead.rate_hourly is None:
        return "rate not stated — ask"
    return f"${lead.rate_hourly:,.2f}/hr equiv. ({lead.rate_raw})"


def render_digest(buckets: Buckets, floor: float, date_str: str,
                  total: int) -> str:
    new_count = sum(
        1
        for bucket in (buckets.reply, buckets.below_floor,
                       buckets.duplicates, buckets.off_track)
        for lead in bucket
        if lead.is_new
    )
    lines: list[str] = [
        f"# ☀️ ClawDigest — Morning Job-Search Digest — {date_str}",
        "",
        f"Scanned **{total}** inbox items · **{new_count} new** since last run · "
        f"W2 floor **${floor:,.0f}/hr**",
        "",
    ]

    def section(title: str, items: list[Lead], note) -> None:
        lines.append(f"## {title} ({len(items)})")
        lines.append("")
        if not items:
            lines.append("_None._")
            lines.append("")
            return
        for lead in items:
            new = " 🆕" if lead.is_new else ""
            lines.append(
                f"- **{lead.role}** — {lead.client}{new}"
            )
            lines.append(
                f"  - Via {lead.label} · {lead.location or 'location n/a'} · "
                f"{fmt_rate(lead)}"
            )
            extra = note(lead)
            if extra:
                lines.append(f"  - {extra}")
        lines.append("")

    section("✅ Reply today", buckets.reply,
            lambda l: "" if l.rate_hourly is not None
            else "No rate in the pitch — reply and ask for the rate first.")
    section("💰 Below floor — hold", buckets.below_floor,
            lambda l: f"Below the ${floor:,.0f}/hr floor — hold or counter at the floor.")
    section("🔁 Duplicates — skip", buckets.duplicates,
            lambda l: f"Same role already pitched by {l.duplicate_of} — do not double-submit.")
    section("🚫 Off-track — skip", buckets.off_track,
            lambda l: "QA / testing track — outside the DevOps/Cloud focus.")
    lines.append("---")
    lines.append("_Generated by the ClawDigest OpenClaw skill. "
                 "Demo data is fictional._")
    return "\n".join(lines) + "\n"


# ---------------------------------------------------------------------------
# State (so re-runs only flag what is new)
# ---------------------------------------------------------------------------


def load_state(path: Path) -> set[str]:
    if path.exists():
        try:
            return set(json.loads(path.read_text(encoding="utf-8")).get("seen", []))
        except (json.JSONDecodeError, AttributeError):
            return set()
    return set()


def save_state(path: Path, seen: set[str]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"seen": sorted(seen)}, indent=2) + "\n",
                    encoding="utf-8")


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------


def run(inbox: Path, out: Path, state_path: Path, floor: float,
        date_str: str) -> Buckets:
    files = sorted(
        p for p in inbox.iterdir()
        if p.is_file() and p.suffix.lower() in {".eml", ".txt", ".md"}
    )
    leads = [extract_lead(p) for p in files]

    seen = load_state(state_path)
    for lead in leads:
        lead.is_new = lead.item_id not in seen

    buckets = classify(leads, floor)
    digest = render_digest(buckets, floor, date_str, total=len(leads))

    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(digest, encoding="utf-8")
    save_state(state_path, seen | {lead.item_id for lead in leads})
    return buckets


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="ClawDigest morning digest builder")
    ap.add_argument("--inbox", required=True, help="Folder of recruiter email files")
    ap.add_argument("--out", required=True, help="Where to write the Markdown digest")
    ap.add_argument("--state", default=None,
                    help="State JSON file (default: <out dir>/clawdigest-state.json)")
    ap.add_argument("--floor", type=float, default=DEFAULT_FLOOR,
                    help="W2 hourly floor in USD (default: 70)")
    ap.add_argument("--date", default=None,
                    help="Date label for the digest header (default: today)")
    args = ap.parse_args(argv)

    inbox = Path(args.inbox)
    if not inbox.is_dir():
        print(f"error: inbox folder not found: {inbox}", file=sys.stderr)
        return 2
    out = Path(args.out)
    state_path = Path(args.state) if args.state else out.parent / "clawdigest-state.json"

    if args.date:
        date_str = args.date
    else:
        from datetime import date

        date_str = date.today().strftime("%A, %B %d, %Y")

    buckets = run(inbox, out, state_path, args.floor, date_str)
    total = (len(buckets.reply) + len(buckets.below_floor)
             + len(buckets.duplicates) + len(buckets.off_track))
    print(f"ClawDigest: scanned {total} leads")
    print(f"  reply today : {len(buckets.reply)}")
    print(f"  below floor : {len(buckets.below_floor)}")
    print(f"  duplicates  : {len(buckets.duplicates)}")
    print(f"  off-track   : {len(buckets.off_track)}")
    print(f"Digest written to {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
