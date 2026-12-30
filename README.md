# The Primer

*A living book that teaches you everything — from your first letters to the frontier of what humankind knows.*

Inspired by the Young Lady's Illustrated Primer in Neal Stephenson's *The Diamond
Age*, this is an interactive, adaptive book that **contains all of Wikipedia** and
is designed to carry a gifted, motivated learner from **preschool to graduate
level over 5–10 years**, depending on the breadth of knowledge they seek.

It runs entirely on your own machine. Once you download the Wikipedia archive, it
works **fully offline** — the whole encyclopedia lives inside the book.

```bash
./run.sh
```

Then open <http://localhost:8747>.

---

## Playing with a controller

Use the handheld's Gamepad mode in a browser on HTTPS or localhost. Press
**Y** for the guide. If the controls move the operating system pointer, switch
the handheld from Desktop mode to Gamepad mode. In the book, open **Menu →
Layout** to choose the 7-inch ROG Ally X or 8-inch Lenovo Legion Go S, or the
12.9-inch iPad Pro when it is the handheld's second screen. The iPad layout
lists every destination in the side rail and keeps the same size at any
display scaling. Automatic picks it for a landscape 4:3 iPad Pro screen.

| Control | Action |
| --- | --- |
| D-pad | Move focus, operate an activity or adjust a slider |
| A / B | Activate or open a field / dismiss or go back |
| LB / RB | Previous or next control in page order, including controls below the fold |
| Menu | Open navigation |
| Left stick | Aim a pointer. Hold A while moving to drag |
| Right stick / triggers | Scroll the pointed or focused panel / page up or down |
| X / Y | Edit a field / show controls |

On the keyboard use **A** to type, **Y** to change case or symbols, **X**
to erase, and **LB / RB** to move the caret. **Menu** saves the field,
**Enter** submits it and **B** cancels the edit. Browser prompts and external
sites use their own controls.

## What it is

The Primer is three things woven together:

1. **The whole encyclopedia.** It reads Wikipedia natively from ZIM archives
   (the format used by [Kiwix](https://kiwix.org)). Ships able to download the
   complete English Wikipedia (~110 GB with images, ~60 GB text-only) or the
   Simple English edition for young readers (~1–3 GB). When online, it also
   serves and permanently caches live Wikipedia, so the book grows toward
   completeness as it is used.

2. **A curriculum spine from age three to master's-level study.** An authored graph
   of **558 lessons across 19 broad fields**, each mapped to encyclopedia
   articles, arranged in six stages:

   | Stage | Name | Level |
   |------:|------|-------|
   | 0 | Seedling | ages 3–5 · preschool & kindergarten |
   | 1 | Sprout | ages 6–9 · primary school |
   | 2 | Sapling | ages 10–13 · middle school |
   | 3 | Tree | ages 14–17 · secondary school |
   | 4 | Grove | undergraduate |
   | 5 | Forest | master's · research & synthesis |

   Domains: Mathematics · Language & Literature · Physics · Life Sciences ·
   Chemistry · Computer Science · History & Civics · Earth & Space · Arts &
   Music · Mind, Society & Philosophy · Radiology · Engineering · Health ·
   Environment & Agriculture · Architecture & Design · Business & Economics ·
   Law & Civics · Education · Communication & Media.

   Every field spans all six stages. The 106 newly added lessons include
   teaching explanations, examples, activities, reflections and assessments.
   Every lesson has an explanatory illustration and an interactive 3D study,
   both attached to that lesson. These
   are learning pathways, not accredited or exhaustive degree programs.
   See [the expansion guide](docs/learning-expansion.md) for scope and maintenance.

   Concepts unlock as their prerequisites are mastered. The graph is a
   **lattice, not a chain**, with prerequisites crossing fields — so quantum
   mechanics genuinely requires linear algebra *and* differential equations,
   and biochemistry requires organic chemistry.

3. **An adaptive tutor that meets you where you are.** The book learns what you
   know and teaches accordingly.

## What it does

- **Memory Garden.** Play five- or ten-card spaced-repetition rounds from
  **Review → Play Memory Garden**. Recall, reveal and rate your answer to grow
  a garden, earn the existing review XP, and see the next scheduled visit.
  Read-aloud and larger controls support younger learners; keyboard controls
  and mobile layouts support everyone. [Game details](docs/memory-garden.md).
- **Learn by doing.** Every module opens with a short interactive sequence:
  introduce the idea, show it, ask you to predict or act, check, explain, then
  try it on a fresh case. Steps include predictions, sorting, ordering,
  matching, missing values, constrained edits, minimum-clue puzzles,
  side-by-side comparisons, parameter explorers and constructions. The server
  marks every response; wrong answers get feedback tied to the specific
  mistake, with hints, a *Why?* and the answer only after two honest tries.
  Finishing records study, not mastery: the quiz on spaced days still decides
  that. [Authoring guide](docs/learning-games.md) ·
  [Coverage report](docs/learning-games-coverage.md).
- **Onboards and places you.** Tell it your age, weekly hours, breadth of
  ambition, and favourite fields. Every new reader starts at Stage 0 with no
  assumed knowledge. A short server-scored placement check can then credit what
  you demonstrate per domain; placement credit is *assumed*, not *proven*.
- **Gives you a daily quest.** Review what's due → learn something new → read
  one article, with visible completion. The day's lessons are stable (they don't
  reshuffle when you reload) and drawn from your chosen domains.
- **Reads any article, in-book.** Every internal link becomes in-book
  navigation; images are proxied and cached so they survive going offline; young
  readers are automatically routed to Simple English.
- **"Ask the Book."** A Socratic tutor panel sits beside every article. It
  grounds itself in what you're reading and matches its register to your age —
  guiding you to answers rather than handing them over. It answers locally by
  default; Claude voices it only once remote answering is explicitly switched
  on (see *Optional: a smarter tutor*).
- **Assesses with authored questions covering every concept**, including
  application and transfer, each with an explanation.
  Papers are sampled at random and options shuffled on every serve, and they are
  length- and position-balanced, so no surface strategy ("pick the longest",
  "pick the first", "pick the one echoing the title") beats chance. Grading
  happens **server-side against the book's own copy** of the paper — a forged
  submission scores zero. From secondary school upward each quiz includes a
  **constructed-response** item you answer in your own words; early stages mix
  picture questions with a **tap-to-order** format. Plus 50 procedural generators
  (counting and phonics through calculus, kinematics, stoichiometry and
  complexity theory) for unlimited practice, and filtered auto-generated
  questions for any of Wikipedia's millions of other articles.
- **Teaches the youngest readers directly.** Every preschool and primary concept
  has an authored, child-voiced mini-lesson **and picture/audio questions with
  spoken prompts** — a child who cannot yet read can navigate, learn and be
  assessed by ear and by tapping, never by typing. The interface reads itself
  aloud (with a voice toggle), enlarges its targets, and shows stars rather than
  percentages for ages 3–9.
- **Remembers what you learn.** Mastery requires **two passing attempts at least
  two days apart** — one lucky quiz is not mastery, and placement credit is
  marked *assumed* until proven. What you learn (and every question you miss)
  becomes spaced-repetition cards (SM-2) that resurface just as you're about to
  forget. Mastery **decays**: forgotten foundations re-lock what they unlocked,
  the headline count regresses with them, and the book tells you what to refresh.
- **Tells your story.** A **19-chapter frame story**, personalised to your name
  *and your pronouns*, runs the whole length of the journey — from *The Book
  That Knew Their Name* to *The Edge of the Map* and a closing epilogue. The
  source text names and genders nobody: it carries `{NAME}` and pronoun tokens
  which are rendered per reader, so the protagonist is you rather than a girl
  called Nell with your name pasted over hers. The book offers she/her and
  he/him, asks rather than guessing when the choice is unknown, and lets you
  change it afterwards. Each chapter turns only when you
  genuinely earn the lesson it leads to, and the book always tells you what it
  is waiting for.
- **Shows your path.** A pacing engine turns your age, hours and breadth into a
  personal year-by-year roadmap to graduate level, priced against real
  instructional time — and tells you what it will actually cost in hours per
  week, rather than reassuring you. A Journey view records every topic you have
  truly mastered.
- **Keeps more than one reader, and lets you set the level per subject.**
  Family profiles (a name and a PIN each, parent or child; see *Family
  profiles*, below) give each person their own record under one copy. The Account screen also carries a slider
  per subject you've chosen, so a reader far ahead in one field and just
  starting another isn't held to one number across both.

## The 5–10 year promise, and what it costs

The **Your Path** view estimates your journey from where you are to graduate
level. The five-to-ten year figure is what it *computes*, not what it assumes:

| breadth | hours/week | estimate |
|---|--:|--:|
| everything, ten fields | 6 | **~25 years** |
| everything, ten fields | 15 | **~10 years** |
| everything, ten fields | 20 | **~7.6 years** |
| a few fields, all the way | 25 | **~3.8 years** |

The whole curriculum prices at **~6,500 hours**. That number is anchored to
instructional time — roughly 13,000 hours for K-12, 4,500 for a bachelor's
degree, thousands more for graduate work — discounted to about a third, which is
what one-to-one adaptive tutoring should buy you: no waiting for the group, no
re-teaching to the median, nothing repeated that you have already shown you
know.

So the promise holds, at **fifteen to thirty hours a week**. That is what an
education costs, and the roadmap says so plainly rather than reassuring you:

> At 6 hours a week this comes to about 25.5 years — the whole plan is 6,496
> hours. Ten years needs 15 hours a week, five needs 31. Fewer fields, or fields
> carried less far, brings both down.

An earlier version of these constants was quietly reverse-engineered from the
marketing claim and priced the whole journey at 2,738 hours, with quantum field
theory at under seventeen. The board caught it. See [BOARD.md](BOARD.md).

---

## Getting the whole of Wikipedia

The book ships with two small demo archives already downloaded:

- **Wikipedia 100** (5,023 core articles, with images, ~48 MB)
- **Simple English Wikipedia** (394,563 articles, text-only, ~937 MB)

To hold the complete encyclopedia, open **The Shelf** in the app and click to
download any archive — it streams in the background and is resumable. Or fetch
one manually into `content/`:

```bash
curl -L -o content/wikipedia_en_all_maxi.zim https://download.kiwix.org/zim/wikipedia/wikipedia_en_all_maxi_2026-04.zim
```

Any `.zim` file dropped into `content/` is picked up automatically (use
**The Shelf → rescan**, or restart). You can also add Wiktionary, Wikibooks,
Wikiversity and more from the same catalogue.

## Optional: a smarter tutor

Claude can voice the Primer's tutor. This takes **two** deliberate steps, and
**remote answering is off until both are done**:

```bash
export ANTHROPIC_API_KEY=sk-ant-...
```

...and then switching it on in the app (the `tutor_remote_ok` setting, `POST
/api/profile/settings {"tutor_remote_ok": true}`). A key on its own changes
nothing: it says the installation *could* answer remotely, which is not a
child's consent to send their questions to a third party. Until the switch is
turned on, the offline engine answers and nothing leaves this machine.

**Privacy note:** once it *is* on, the reader's tutor chat messages and short
excerpts of the article being read are sent off this machine to
api.anthropic.com to generate replies. Nothing else (no profile, mastery
record, or reading history) is sent, the app discloses the remote engine in its
UI and on `/api/state` (`tutor_remote`), every reply carries a `remote` flag,
and the switch works in both directions at any time without touching the
environment variable.

With the switch off, or with no key at all, the tutor uses a fully offline
Socratic engine.

---

## How it's built

Pure-Python backend, no build step for the frontend.

```
primer/
  wiki.py        ZIM reader (libzim) + live Wikipedia + permanent cache + search
  render.py      rewrites AND allowlist-sanitizes article HTML for safe in-book display
  curriculum.py  the concept graph; prerequisite, stage-gate and unlock-requirement logic
  learner.py     SQLite profile, mastery (2 spaced passes + decay), SM-2 deck, XP/streaks, backups
  store.py       the one connection factory: local SQLite files, or Turso (libSQL) in the cloud
  practice.py    50 procedural exercise generators, counting → calculus, phonics → logic gates
  quiz.py        authored banks, filtered cloze, constructed response, cards from misses
  tutor.py       "Ask the Book" — Claude tutor with rule-based Socratic fallback
  pacing.py      turns age/hours/breadth into a year-by-year roadmap, priced honestly
  library.py     Kiwix archive catalogue + background resumable downloader
  server.py      FastAPI app tying it all together
data/
  curriculum/    19 field files · 558 lessons · six stages from age 3 to master's
                 teaching text, authored assessments, diagrams and model bindings
  story/         the 19-chapter frame story
web/             book-styled single-page app (vanilla JS, no build, WCAG-AA, dark mode)
tests/           pytest regression suite (unit + HTTP layer)
content/         ZIM archives, the learner database and its rotating backups
```

Requirements: Python 3.10+ and the pinned packages in `requirements.txt`.
CI exercises Python 3.10 and the Vercel runtime pinned to Python 3.12.
The security-patched networking and image dependencies require Python 3.10+.
For a first run with a specific interpreter, use `PRIMER_PYTHON=/path/to/python3.12 ./run.sh`.
For an older virtual environment, create a new Python 3.10+ environment and install
`requirements.lock.txt`; preserve the old environment if needed. Reader records under
`content/` are independent of the virtual environment. In an existing supported
environment, install the current lock file before starting the updated application.
`run.sh` sets up a virtualenv on first launch.

For regression tests, install the same locked development and source-checking dependencies as CI:

```bash
.venv/bin/python -m pip install --requirement requirements.lock.txt --requirement tools/requirements-math-illustrations.txt --requirement tools/requirements-anatomy-source-checks.txt
.venv/bin/python -m pytest tests/ -q
```

## Where the record lives

**Locally: nothing to configure.** The reader's whole record is a SQLite file
under `content/`, and the article cache is another one. One file, no server,
copyable to a USB stick, readable in twenty years. This is the default and the
recommended way to run the book; set no environment variables and nothing about
it has changed.

**In the cloud, that stopped working.** On a serverless host such as Vercel the
filesystem is read-only apart from `/tmp`, and `/tmp` belongs to one warm
instance for a few minutes. The hosted demo therefore **forgot its reader
between requests**: you would answer a placement quiz, the next request would
land on a different instance with an empty database, and the book would greet
you as a stranger. Nothing was corrupted — there was simply nowhere durable to
write.

**The fix is Turso** ([libSQL](https://turso.tech)), which is SQLite over the
wire: same dialect, same `?` placeholders, same `ON CONFLICT`. Set two
environment variables and every store — profile, mastery, review deck, served
papers, article cache — persists in one managed database instead of a
disposable file:

```bash
export TURSO_DATABASE_URL="libsql://your-database.turso.io"
export TURSO_AUTH_TOKEN="..."
```

On Vercel, adding the `tursocloud/database` Marketplace integration injects
both. Unset them and the book is local again, immediately: the backend is
chosen per connection, from the environment as it stands at that moment.

**Preview deployments never use the remote database.** The integration
provisions one database across Production, Preview and Development, which means
a preview built from any open pull request would otherwise boot, run
`_init_db()`, and apply *that branch's* migrations to the production reader's
record — how production once came to be running pre-migration code against a
post-migration schema. `primer/store.py` refuses the remote database whenever
`VERCEL_ENV=preview`, falling back to the ephemeral per-instance SQLite that is
the right shape for a preview anyway: empty, disposable, harmless. Set
`PRIMER_ALLOW_PREVIEW_REMOTE=1` only if the preview genuinely has a database of
its own.

**Family profiles.** Every reader is a profile with a name, a role (parent or
child) and a four-digit PIN. `/sign-in` is the book's own door: tap your name,
type your PIN. A session cookie (HttpOnly, six months) then says who is
reading; **Switch profile** on the Account page ends it.

- **Parents** add, rename and remove profiles (children and other parents),
  reset any PIN, see each child's progress on the **Family** page (`/family`),
  and change the settings a child cannot: the online tutor, reading aloud,
  how the story addresses them, and pace (hours a week and each subject's
  level).
- **Children** read as themselves only. They set up their own book once and
  keep theme, text size and motion as their own.
- **Who sees what.** The **owner** is the first profile ever made (the parent
  created with the setup code); they read the whole book, cannot be removed,
  and only they change their own name or PIN. **Other adults** read
  everything except the radiology field and send the owner suggested edits
  from the **Feedback** page (`/feedback`), optionally about the lesson they
  were on; the owner answers each one there (accepted, implemented or
  declined, with a note) and the adult sees the answer. **Children** see only
  the modules for ages 3 to 13 (Seedling, Sprout and Sapling) and no
  radiology. The server enforces this (`primer/access.py`): a hidden module
  does not exist for that reader, so a direct link to it is a 404.
- **Wrong PINs lock a profile**: five misses in a row lock it for five
  minutes, and each further miss doubles the lock, up to a day. A parent
  resetting the PIN unlocks it.

A hosted copy with no profiles yet asks for a **setup code** to make its first
parent: `PRIMER_ACCESS_PASSWORD`, so that whoever finds the URL first cannot
make themselves the parent. After that the setup code opens nothing for a
person. It is still accepted as Basic auth (`curl -u primer:<code>`), reading
as reader 1, so health checks and CI need no cookie jar. A Vercel deployment
with neither a profile nor a setup code fails closed. A local book opens with
no sign-in until somebody makes a profile (Account → **Set up profiles**), or
a `PRIMER_ACCESS_PASSWORD` is set.

**The reset.** The first time this code opens a database from before family
profiles (it has a `profile` table but no `accounts` table), it deletes every
reader, session and piece of learning history, and everyone starts again as a
profile. The article and image caches are kept. A database this code created
is never reset.

All of this lives in `primer/store.py`. It is a single seam — the learner, wiki
and sittings stores each call one `connect()` — and it is deliberately
asymmetric. With no variables set it hands back a genuine `sqlite3.Connection`
with exactly the PRAGMAs the three call sites used to set for themselves; the
remote path is an adapter that presents the same interface on top of the libSQL
client, papering over the places where that client is not a DB-API driver
(no `executescript`, no `sqlite3.Row`, no cursor, no implicit transaction, its
own exception classes). Three honest caveats:

- `PRAGMA journal_mode=WAL` and `busy_timeout` are answered locally and never
  sent. Both describe a local file and a local lock; a managed database over
  HTTP has neither, and handles concurrency server-side.
- The HTTP client autocommits individual statements. Critical shared writes
  (single-use papers, mastery updates and daily effort XP) therefore use
  atomic claims or compare-and-swap retries, but a process or network failure
  can still interrupt a larger multi-statement operation between its writes.
- `PRIMER_BACKUP_DIR` and the daily rotating backups in `content/backups/` are
  page-copies of a local file and do not apply to Turso. Turso is
  provider-managed, so hosted deployments rely on its point-in-time backups.

## Design notes & honest limits

- The curriculum graph is a **spine, not a cage.** Beyond the 558 authored
  concepts, every one of Wikipedia's millions of articles is reachable by search
  and by following links — and reading any of them logs progress and can feed
  your review deck.
- **Age never grants placement credit.** Every reader starts at Stage 0. The
  server-scored placement check credits demonstrated standing as *assumed*, not
  *proven*, and those foundations can be quizzed at any time.
- **Auto-generated questions never count.** An audit put their defect rate at
  65% — mostly items solvable from grammar alone — so they were retired from
  grading entirely. A second hand audit, this time *after* the filters and on
  real article text, put the current rate at **72.5% (29 of 40, 95% CI
  57–84%)**: better than the generator was, still bad, and the reason these
  items stay unmarked. Method, sheet and limits are in
  [tools/hand-audit-cloze-2026-08.md](tools/hand-audit-cloze-2026-08.md); rerun
  it with `python3 tools/audit_cloze.py`. A third pass in 2026-08 measured 55%
  (22 of 40) after a precision round — better again, still a coin flip — and on
  that evidence the last place they appeared, the unmarked self-check for free
  reading, was **retired** rather than shipped behind a warning label. The
  generator survives only as the audit's measurement apparatus; nothing in the
  app calls it. Every one of the 558 curriculum lessons carries a fixed,
  versioned item bank. The new expansion includes AI-assisted authored content;
  it is not generated afresh when a learner opens a quiz.
- **Backups are same-disk until you say otherwise.** The learner record is
  copied daily into `content/backups/` on a tiered schedule (~5 daily, 4
  weekly, 12 monthly). That protects against mistakes, not against a dead
  drive: both copies are on the same disk. Set **`PRIMER_BACKUP_DIR`** to a
  path on removable or synced storage and the copies land off-disk. The server
  logs the backup location and this warning at startup, and reports it on
  `/api/state` as `backup.off_disk` — decided by comparing filesystem device
  ids, so pointing the variable at another folder on the same drive is
  correctly reported as still same-disk.
- **Assessment checks target surface clues.** Regression tests sample real
  papers and check that choosing by option position or length cannot reliably
  pass the mastery threshold. Answer keys stay on the server. These checks
  complement subject review; they do not establish educational validity alone.
- The book has been reviewed by a standing **expert board** (educators, a
  learning scientist, a game designer, a UX designer and an engineer) against
  ten benchmarks — see [BOARD.md](BOARD.md) for the rubric, scores and change log.
- Content and archives come from Wikipedia/Wikimedia and the Kiwix project,
  under their respective licences (article text is CC BY-SA).
