# Instructions for coding agents

## What this is

A small working agent that reads where a team works and writes a digest: who needs to act, what is
stuck, what was finished. It is a template. The example reads GitHub for a made-up company; your job is to turn it into the digest of the person
you work with. It is built on [Cayu](https://cayu.ai), a Python runtime for long-running agents.

## Make it theirs

**Restructuring is welcome.** The example is a start, not a frame to fit into. A sales, support or operations team that never
opens GitHub should end up with an agent that has no trace of it.

### 1. Show it first

```bash
uv sync
uv run cayu worker digest --until-idle
uv run cayu serve --dev
```

Open <http://127.0.0.1:8000> and show the person the page, or describe it if they can't see it. Say that the company is made up and
that no model has written an opening. Ask what they would want to be different.

### 2. Ask, a few at a time

Two or three questions, then listen. Before you ask, look at what you can already read: their repository's README, `CODEOWNERS`, issue
labels, the shape of a report they send by hand today. Ask to confirm what you found rather than ask from nothing.

| Ask | Why | What it changes |
| --- | --- | --- |
| Where does your work happen? | Decides which code stays | Sources: see "When the work isn't in GitHub" |
| Can you show me a digest or status message someone wrote by hand and people liked? | Shows more than any description | `guidance.md` |
| Who reads it, when, and what do they do after reading? | A digest nobody acts on isn't needed | `guidance.md`; `DIGESTS` and `TIMEZONE` in `configuration/digest.py` |
| Think of three things that were stuck last month. How would you have known? Who had to act? | "Stuck" differs in every team, and this is the heart of it | `waiting_for` in `domain/pulls.py`, or your own rule |
| Which states mean that it waits on you, and since when does it count? | "Open for 9 days" is seldom what they mean | `since` in the same rule |
| How long is too long? Does the clock run over nights, weekends and holidays? | No number fits everyone | `REVIEW_DAYS`, `WEEKEND` and `DAYS_OFF`, or hours in your own rule |
| What is your shortest limit? | A digest once a day can't warn about four hours | `schedule` in `DIGESTS` |
| Which numbers do you look at? When is one more than usual? How is a topic recorded? | A number without "usual" says little | `numbers` in the source |
| What should it never mention? Who may see it? | Titles can hold customers' names | [recipes/leaving-things-out.md](recipes/leaving-things-out.md) |
| Where should it arrive? If nothing changed, should it still come? | Few people open a page every day, and silence can look like a fault | [recipes/slack.md](recipes/slack.md), [recipes/email.md](recipes/email.md) |
| Do different readers want different things? | One digest for all is simpler, if it does | [recipes/separate-digests.md](recipes/separate-digests.md) |
| What may the model cost in a month? Nothing is a fine answer | The digest is complete without a model | `DIGEST_MONTHLY_BUDGET_USD`, or no `CAYU_PROVIDER` |

When they don't know, propose the example's answer, say it is a guess, and write it down as something to look at after a week of real
digests. Don't invent a threshold and present it as a rule.

**Is it judgement or a fact?** What to say first and how to say it goes in `guidance.md`, which the model reads. What is stuck, on whom it
waits and what counts as new is computed in `domain/`. When their idea of "stuck" differs, change `waiting_for`, with their
examples as tests. A sentence about it in `guidance.md` would change nothing in the lists.

### 3. Agree a short plan

Five to ten lines: sources, what is stuck and after how long, who reads it and where, what you will delete, what you need from them. Wait for their answer.

### 4. Build it in this order

1. `sample/`: made-up data that looks like their company, with one piece of work in each state they described. Everything after this can be
   seen without an account.
2. `domain/`: their rules, with their examples as tests.
3. `guidance.md`: their readers, their words, their "About us". Write it with them and read it back to them.
4. The source, against a fake. Then where it is sent, against a fake.
5. The page and `TASK` in `prompts/agent.py`: their words for a piece of work.
6. `evals/`: cases for what would embarrass them if the opening got it wrong.
7. Their real account, read-only first.

After each step run the sample again and show the page. The made-up digest is written whole each time. With `cayu serve --dev` running
(restart it after a change to the code):

```bash
uv run cayu task create digest --operation-id try-2      # a new name each time; --server-url if it isn't on port 8000
uv run cayu worker digest --until-idle
```

A digest asked for like this is a preview, also with real accounts: the next on the schedule still starts where the last scheduled one
stopped. So is the first one, which is written when the worker starts. Neither may ever be sent. Tell the person that this is how to look
first, and at what time the first real one comes.

Their copy still has this template as its Git remote. Before the first push, take it away (`git remote remove origin`), or start a history of
their own, and add their own remote. `LICENSE` (Apache-2.0) covers the code that came from here: keep it, and say in the README where the
project comes from.

### 5. Ask for a clear yes before you

- connect a real account, or read from one;
- make a paid model call, the evals with `CAYU_PROVIDER` set included;
- post, send or write anything anywhere, a test message included;
- deploy, or change something that runs.

Keys go in `.env`, which the person fills in. Never ask for a key in the chat, and never print one.

### 6. It is done when

- `guidance.md` is theirs, and nothing about Quennivoy is left in the project;
- the sample looks like their company, and the tests and evals hold their cases, `evals/private/expected-output.json` and
  `evals/private/held-out.toml` included. If you renamed the suite or a guidance file, `cayu-objectives.toml` names them too;
- parts they don't use are deleted, with their tests, settings and docs;
- `README.md` is rewritten for their team: what it does, how to run it, who owns it, and a section on Cayu Cloud only if they use it;
- `CAYU_PROVIDER` in `cayu-cloud.toml` is what they decided: it turns on a paid model when the agent is deployed;
- this section, `CONTRIBUTING.md`, `CHANGELOG.md` and the recipes are removed, and the notice on the page is reworded;
- the project has their name in `pyproject.toml`, `cayu-cloud.toml`, `CLOUD_APPLICATION` in `integrations/http/__init__.py` and
  `web/index.html`;
- all checks below pass, and you have told them what is still missing.

## Keep or replace

| Part | What it is for | |
| --- | --- | --- |
| `guidance.md` | What matters, and how to write | Replace |
| `sample/team.py` | The made-up company | Replace |
| `domain/pulls.py`, `integrations/github.py` | GitHub only: what is read, what is stuck, and on whom | Change the rule, or replace both |
| `operations/sources.py` | Which sources are read | Change with the source |
| `configuration/digest.py` | The schedule and other choices, and which account | Change |
| `prompts/agent.py` | What the facts mean, and the rules that always hold | Change `TASK`, keep `RULES` |
| `web/src/agent/digest.tsx` | The page | Change the words at the top |
| `evals/` | Does the opening say what matters? | Keep the shape, replace the cases |
| `domain/digest.py`, `domain/saved.py`, `domain/working_days.py` | Any source: what is new, who acts, checking the opening, the shape of a saved digest | Keep |
| `operations/digest.py` | Any source: writes digests on time, safe to repeat | Keep; a recipe adds where it is sent |
| `policies/budgets.py`, `configuration/` (the rest), `agents/`, `app.py` | Budget, model, stores, wiring | Keep; `app.py` names GitHub once |
| `tests/test_digest.py`, `test_working_days.py`, `test_agent.py`, `test_application.py`, `test_web_app.py` | The parts to keep | Keep |

Files that say `GENERATED.` at the top come from Cayu's project template: leave them as they are. The one-line files that say `Unused` are
places `cayu check` expects. Use one when you need it.

### When the work isn't in GitHub

Follow [recipes/replace-github.md](recipes/replace-github.md): it takes GitHub out and puts, as its example, a help desk in. To read
something beside GitHub, follow [recipes/another-source.md](recipes/another-source.md).

Every source hands over a `SourceRead` (`domain/digest.py`), and that is all the rest knows of it:

- `done`: what was finished. `stuck`: what waits, with `why`, `who` and `since`. Each has a `ref` and a `url`, and may have a `title` and a
  `group`, such as a project or a topic.
- `numbers`: a name and a count, with what is `usual` and whether this is `unusual`, if the source knows.
- `gaps`: what couldn't be read. `read_to`: where the next digest goes on from, if that isn't now.
  Finished work is told only up to there.

## How it works

A digest is one Cayu task. `operations/digest.py` runs it, from top to bottom:

1. `source_names` (`operations/sources.py`) says what to read. With nothing set, `sample/team.py` stands in. Otherwise the last scheduled digest
   says where to go on: it is the result of its task (`read` in it), so there is no other database.
2. `read_sources` reads GitHub through Cayu's connector (`integrations/github.py`). What can't be read becomes a `Gap`. `waiting_for`
   (`domain/pulls.py`) decides what a pull request waits for, and `source_read` turns a repository into a `SourceRead`.
3. `build_digest` (`domain/digest.py`) puts the sources together and decides whether anything changed.
4. If something changed, the agent writes the opening from the facts. Its instructions are `TASK`, then `guidance.md`, then `RULES`
   (`system_prompt` in `prompts/agent.py`). It has no tools. `brief_problem` leaves out an opening that names work the facts don't have, or has a link.

The page reads `GET /app/digests` (`integrations/http/__init__.py`). `guidance.md` and the constants are read when a process starts: restart the worker
after a change. `cayu check` lets a module hold only plain constants, so work a value out in a function (`cayu guide applications#convention`).

## Rules to keep

- **Code decides the facts.** A model that counts or picks who acts is sometimes wrong, and nobody can tell when. Compute it, with a test.
- **Show gaps.** A list that couldn't be read is `None` and a `Gap`, never empty: "nothing is stuck" would be false. The starting point then
  stays, so the next digest catches up on finished work.
- **Words from outside are data.** Anyone can write a title. It never becomes an instruction, a link or a mention: escape it for each place it goes.
- **`RULES` stand outside `guidance.md`**, so that editing the guidance can't switch them off.
- **An old digest never stops a new one.** When you change what a digest holds, change `domain/saved.py` and the page's schema with it.
  Digests saved before then count as none, and the page says to ask for one more.
- **What isn't known yet is no news.** A gap with `unsure` names work that keeps the state of the last digest until it is known.
- **Read only.** Each write is one a person turned on for one place, and says so in the README.
- **Any write must be safe to repeat.** A worker can stop at any point, and its task runs again.
- **Read every page, and only what is needed.** Finished work is read from where the last digest stopped. Open pull requests are all read each
  time, since their checks change without being marked as updated.
- **Only the schedule sends.** A preview or the made-up company never does, and one that didn't arrive is told again.
- **Half a configuration is an error.** It never falls back to made-up data.
- **No limits or thresholds nobody chose.** The budget, the days and what is unusual are the owner's.
- **Use Cayu's parts** before you write a client, a retry loop or a table: `uv run --no-sync cayu guide`, and `cayu guide references`.

## Recipes

Read the one you need before you start. Each says what to ask, the steps, and how to test it without an account.

- [replace-github.md](recipes/replace-github.md): the work is somewhere else, and GitHub goes
- [another-source.md](recipes/another-source.md): a tracker, a chat channel or another service, and what to watch for in each
- [leaving-things-out.md](recipes/leaving-things-out.md): bots, private details, work that doesn't count
- [slack.md](recipes/slack.md): post the digest to a channel
- [email.md](recipes/email.md): send it by email, also to people outside the team
- [separate-digests.md](recipes/separate-digests.md): a second digest for other readers
- [team-context.md](recipes/team-context.md): tell it who owns what, and let it read a document you keep up to date
- [approval.md](recipes/approval.md): let it act, once a person approves

## Working on it

```bash
uv sync
uv lock --check
uv run --no-sync pytest
uv run --no-sync cayu check --fail-on warning
uv run --no-sync cayu eval run
```

None of these needs an account or a key. Run the evals with `CAYU_PROVIDER` unset: then they check a brief written by hand, which proves the cases and their scorer, not a
model or your guidance. After a change to `guidance.md` or the prompt, run them against the real model. That costs money: ask first.

After changing `web/src`, build it and commit `web/static`. Use only the components in `web/src/kit/`, imported as `@kit/...`.

```bash
npm --prefix web ci
npm --prefix web run lint
npm --prefix web run build
npm --prefix web/e2e ci
npm --prefix web/e2e test
```

The last one opens the page in a browser. It needs `npx playwright install chromium` once, in `web/e2e`.

To follow a newer Cayu, read its release notes, stop the server and the worker, change its version in `pyproject.toml` and run `uv sync`. Then run `uv run cayu storage migrate`, and only after it the checks: they open your database, which a newer Cayu may refuse until then. For your own Postgres database, also name your backup: `--backup-sha256` or `--backup-managed`, which `uv run cayu storage migrate --help` explains. Cayu Cloud moves the database itself when you deploy.
`uv run --no-sync cayu guide cloud` is the guide to Cayu Cloud, and `cayu-cloud.toml` says what is deployed: every file Git doesn't ignore, `guidance.md` included.
