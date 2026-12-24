# ClawDigest — DevOps Job-Search Morning Digest 🦞

An [OpenClaw](https://openclaw.ai) skill that turns a folder of recruiter
emails into a ranked morning digest: it extracts the role, client, location
and rate from every pitch, **deduplicates the same role pitched by multiple
recruiters**, flags offers below a **$70/hr W2 floor**, parks **off-track
(QA/testing)** roles, and delivers one clean Markdown digest — *Reply
today*, *Below floor — hold*, *Duplicates — skip*, *Off-track — skip*.

Built for the **DEV OpenClaw Challenge: Round 2** (Workshop Wonders track).
All sample data is **fictional** — invented recruiters, firms, and clients
on `.example` domains.

![ClawDigest demo](demo/clawdigest-demo.gif)

## Why

Anyone running an active DevOps job search gets the same role pitched by
three different staffing firms in the same week — and being submitted to
the same client twice, through two vendors, can quietly disqualify you.
Reading every pitch, comparing rates, and spotting the duplicates by hand
is 30–45 minutes of daily drudgery. ClawDigest does it in seconds, on a
schedule, before the first coffee.

## How it works

OpenClaw orchestrates the workflow; a deterministic builder does the
parsing:

1. **Trigger** — a chat message, a headless `openclaw agent exec` call, or
   the weekday 7:30 AM cron schedule.
2. **Gather** — the agent lists the inbox folder with its file tools.
3. **Build** — the agent runs `skill/scripts/clawdigest.py` (Python 3,
   standard library only) with its shell tool. The builder:
   - parses each email file (`.eml` / `.txt` / `.md`),
   - extracts role, client, location, and rate (annual salaries are
     normalized to an hourly equivalent at 2,080 hrs/yr),
   - groups duplicate pitches of the same role + client and keeps the
     highest-rate pitch as canonical,
   - classifies every lead against the rate floor and the off-track list.
4. **Review** — the agent reads the generated digest back and sanity-checks
   the counts.
5. **Deliver** — the agent sends a short summary in chat and saves the full
   digest to `output/morning-digest.md`.
6. **State** — `output/clawdigest-state.json` remembers previously seen
   leads, so re-runs only flag what is new.

The full agent-facing workflow lives in [`skill/SKILL.md`](skill/SKILL.md).

## Setup

Requirements: Python 3.10+ (standard library only) and, to run it as an
agent workflow, OpenClaw (free, open source — see
[docs.openclaw.ai](https://docs.openclaw.ai)).

```bash
git clone <this-repo> clawdigest
cd clawdigest

# 1. Try the builder directly on the bundled fictional sample inbox:
python3 skill/scripts/clawdigest.py \
  --inbox sample-inbox \
  --out output/morning-digest.md \
  --floor 70

cat output/morning-digest.md

# 2. Run the tests:
python3 -m unittest discover tests -v

# 3. Use it as an OpenClaw skill:
#    - copy or symlink the `skill/` folder into your OpenClaw workspace's
#      skills directory (or open this repo as the workspace),
#    - drop recruiter emails (one file per email) into an `inbox/` folder,
#    - then ask your agent: "Run the ClawDigest skill and send me the
#      summary." — or headless:
openclaw agent exec --cwd . \
  --message "Run the ClawDigest skill and send me the summary."
```

### Configuration

| Option     | Default                        | Meaning                              |
|------------|--------------------------------|--------------------------------------|
| `--inbox`  | *(required)*                   | Folder of recruiter email files      |
| `--out`    | *(required)*                   | Digest Markdown output path          |
| `--state`  | `<out dir>/clawdigest-state.json` | Seen-leads state file             |
| `--floor`  | `70`                           | W2 hourly floor in USD               |
| `--date`   | today                          | Date label for the digest header     |

Emails are parsed from labeled lines (`Role:`, `Client:`, `Location:`,
`Rate:`) with subject-line and rate-regex fallbacks, so lightly formatted
pitches still parse.

## Demo

- Animated demo: [`demo/clawdigest-demo.gif`](demo/clawdigest-demo.gif)
- Video: [`demo/clawdigest-demo.mp4`](demo/clawdigest-demo.mp4) (~6 s)
- Real terminal transcript: [`demo/terminal-session.txt`](demo/terminal-session.txt)
- Regenerate the demo assets: `python3 demo/render_demo.py` (the builder
  output in the demo is captured from a live run — nothing is faked), then
  rebuild the MP4 with the `ffmpeg` command in that script's header docs.

Sample output (from the fictional inbox): 10 leads scanned → 5 to reply to,
2 below floor, 2 duplicates skipped, 1 off-track QA role skipped.

## Project layout

```
clawdigest/
├── skill/
│   ├── SKILL.md              # the OpenClaw skill (workflow the agent follows)
│   └── scripts/
│       └── clawdigest.py     # deterministic builder (stdlib only)
├── sample-inbox/             # 10 fictional recruiter emails
├── tests/
│   └── test_clawdigest.py    # unit + end-to-end tests (12 tests)
├── demo/                     # GIF / MP4 / transcript + renderer
└── output/                   # generated digest + state (git-ignored)
```

## Safety & scope

ClawDigest is **read-only**: it never emails recruiters, never submits
anyone anywhere, and never touches a real inbox unless you point it at
one. The human always replies. Demo data is fictional — do not mix real
personal data into a public demo.

## License

MIT — see [LICENSE](LICENSE).
