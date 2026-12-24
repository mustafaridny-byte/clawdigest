---
name: clawdigest
description: >
  Morning job-search digest. Scans a folder of recruiter emails, extracts
  role / client / location / rate, deduplicates roles pitched by multiple
  recruiters, flags offers below a W2 hourly floor and off-track (QA /
  testing) roles, and delivers a ranked Markdown digest. Use when the user
  asks for their morning digest, a recruiter-inbox summary, or on the
  weekday 7:30 AM schedule.
metadata:
  openclaw:
    emoji: "🦞"
    requires:
      bins: ["python3"]
---

# ClawDigest — DevOps Job-Search Morning Digest

You are running the **ClawDigest** skill. This is a multi-step workflow —
you (the OpenClaw agent) orchestrate it end to end: gather the inputs, run
the deterministic builder with your shell tool, review the result, and
deliver a short summary to the user. The builder script does the parsing;
you own the workflow, the state, and the delivery.

## Configuration

- **Inbox folder:** `inbox/` inside this workspace (recruiter emails saved
  as `.eml`, `.txt`, or `.md` files, one per email).
- **Builder:** `skill/scripts/clawdigest.py` (Python 3, standard library
  only, no network).
- **Output:** `output/morning-digest.md`
- **State:** `output/clawdigest-state.json` — remembers which leads were in
  previous digests so re-runs only flag what is **new**.
- **Rate floor:** $70/hr W2 (override with `--floor` if the user changes it).

## Workflow

1. **Gather.** Use your file tools to list the inbox folder. If it is empty
   or missing, tell the user there is nothing to digest and stop.
2. **Build.** Run the builder with your shell tool:

   ```bash
   python3 skill/scripts/clawdigest.py \
     --inbox inbox \
     --out output/morning-digest.md \
     --state output/clawdigest-state.json \
     --floor 70
   ```

   The builder extracts role, client, location, and rate from every email;
   normalizes annual salaries to an hourly equivalent (÷ 2080); groups
   duplicate pitches of the same role + client (keeping the highest-rate
   pitch as canonical); classifies each lead into *Reply today*,
   *Below floor — hold*, *Duplicates — skip*, or *Off-track — skip*
   (QA/testing roles); and writes the digest.
3. **Review.** Read `output/morning-digest.md` back with your file tool.
   Sanity-check the counts against the builder's stdout. If the builder
   failed, report the error to the user — never invent a digest.
4. **Deliver.** Send the user a short chat summary: how many items were
   scanned, how many are new, the *Reply today* list (role — client —
   rate), and anything below the floor. Attach or link the full digest
   file. Keep the summary under ~15 lines; the file has the detail.
5. **Remember.** Note the digest date and the reply-today count in your
   memory/state notes so tomorrow's run can say what changed.

## Triggers

- **Chat:** the user says "morning digest", "run ClawDigest", or "what
  came in from recruiters?"
- **Headless:** `openclaw agent exec --cwd <workspace> --message
  "Run the ClawDigest skill and send me the summary."`
- **Schedule:** weekday cron, 7:30 AM local — e.g. in `openclaw.json`:

  ```json
  {
    "cron": [
      {
        "schedule": "30 7 * * 1-5",
        "message": "Run the ClawDigest skill and send me the summary."
      }
    ]
  }
  ```

## Rules you must follow

- **Never fabricate leads.** Every line in the digest comes from the
  builder script reading a real file in the inbox.
- **Never send email or messages to recruiters.** ClawDigest is read-only:
  it ranks and flags; the human replies.
- **Duplicates are a safety feature.** The same role pitched by several
  recruiters must stay in the *Duplicates* bucket — being submitted to the
  same client twice through different vendors can disqualify a candidate.
- **Demo data is fictional.** The bundled `sample-inbox/` uses invented
  recruiters, firms, and clients on `.example` domains. Do not mix real
  inbox data into a public demo or post.
