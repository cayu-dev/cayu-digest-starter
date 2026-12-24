# Team digest

An agent that reads where your team works and writes a short digest: who needs to act, what is stuck, and what was finished.
This is a template: a small working example, with the guidance your coding agent needs to turn it into yours. The example reads
GitHub, for a made-up company.

## Make it yours

Paste this into Claude Code or Codex. It asks you about your team and changes the code to fit.

```text
Help me build a team digest agent, starting from this template:
https://github.com/cayu-dev/cayu-digest-starter

1. Clone it into a new folder and read AGENTS.md.
2. Run it on its made-up data and show me what it does.
3. Ask me about us, a few questions at a time: where our work happens, who reads the digest and when, what counts as stuck, and where it should be sent.
4. Agree a short plan with me. Then change the guidance, code, tests and evals to fit us, and take out what we don't need.
5. Show me the result, and tell me what is still missing.

Ask me before you connect a real account, spend money on a model or deploy anything. Never ask me to paste a key into this chat.
```

## See it work first

You need [uv](https://docs.astral.sh/uv/). No accounts and no model key. Clone this repository, then:

<!-- new-user-test: setup -->
```bash
uv sync
```

<!-- new-user-test: check -->
```bash
uv run cayu worker digest --until-idle
```

<!-- new-user-test: serve http://127.0.0.1:8000/ -->
```bash
uv run cayu serve --dev
```

Open <http://127.0.0.1:8000>. Everything there is worked out by code from `sample/team.py`. With a model connected, a few sentences
stand above it. Without one the digest is still complete, so you can leave it that way.

## How it works, and why

1. **It wakes up on a schedule.** Each digest is a task that is saved, so one that was interrupted is written again, and
   digests missed while nothing ran become one.
2. **It goes on from the last digest.** Nothing is told twice, and finished work that couldn't be read is caught up later.
   One you ask for by hand is a preview: the next on the schedule covers all of it again.
3. **It reads, and says what it couldn't read.** "Nothing is stuck" is only true if everything could be read.
4. **Code works out the facts**: what is stuck, why, and whose turn it is. A model would get some of that wrong, and you couldn't tell
   which. Code can be tested.
5. **A model writes only the opening**, from those facts and from [guidance.md](guidance.md), where you say in plain words what matters. That
   is judgement, which models are good at and rules are not. When nothing changed, it isn't called.
6. **Code checks the opening.** One that names work that isn't in the facts, or has a link, is left out. The model has no tools, so
   whatever a title says, it can't do anything.

## What you'll probably change, and what to keep

Change `guidance.md`, what counts as stuck (`domain/pulls.py`), the schedule (`configuration/digest.py`), where it reads and where it sends.
If your work isn't in GitHub, one recipe takes GitHub out. Others in [recipes/](recipes/) add Slack, email, another source, a second
digest for other readers, more context, and actions a person approves.

Keep the split between code and model, the shown gaps, and the rule that everything can run twice. [AGENTS.md](AGENTS.md) says why.

## Connect your own accounts

Copy `.env.example` to `.env`, which git ignores, and set:

- `DIGEST_REPOSITORIES`: the repositories to read, such as `example/web,example/api`.
- `GITHUB_TOKEN`: if you use GitHub's command line, `gh auth token` prints one that works for every repository you can read. Fine-grained
  tokens have no permission for checks, so with one the digest can't tell which checks fail. For a narrower key, use a GitHub App
  (`GITHUB_APP_ID` and `GITHUB_APP_PRIVATE_KEY`) that may read Actions, checks, commit statuses, contents and pull requests.
  The digest reads no files, but without "contents" GitHub doesn't say which branch is the default, and nothing of the repository is read.
- `CAYU_PROVIDER` and that provider's key, for the opening, if you want one. OpenRouter also needs `CAYU_MODEL`, and Cayu Gateway `CAYU_GATEWAY_BASE_URL`.

If your pull requests ask a team for a review, a GitHub App also needs the organization's "Members" permission, to read. Without it GitHub
refuses the team's name, and the digest says that the repository's open pull requests couldn't be read. Give the App that permission and
add `"members": "read"` to `READ` in `integrations/github.py`. This hasn't been tried on a real account. A GitHub connection on Cayu Cloud
takes permissions for repositories only, so there it can't be given this one.

Then run these two, each in its own terminal, for as long as you want digests. Restart both after a change.

<!-- new-user-test: skip needs your GitHub key and runs until you stop it -->
```bash
uv run --env-file .env cayu worker digest
uv run --env-file .env cayu serve --dev
```

The first digest is written at once, as a preview. For another one now, while both run, give the request a new name. (If the server isn't
on port 8000, add `--server-url`.)

<!-- new-user-test: skip needs a worker that keeps running -->
```bash
uv run cayu task create digest --operation-id before-standup
```

## What it costs

One short model call for each digest in which something changed. `DIGEST_MONTHLY_BUDGET_USD` caps what the model costs in a month: once it
is spent, digests come without the opening. With a budget set, a model Cayu has no price for isn't called at all. What was
spent is in the Developer dashboard, linked from the page.

## What it can and can't do

- It only reads. Nothing is sent anywhere: you open the page. The recipes for Slack and email change that.
- It covers open pull requests, and those merged into the default branch. Issues, and commits pushed without a pull request, aren't covered.
- The help desk's number in the example is made up, to show that a digest can hold numbers. The GitHub part only counts what is open.
- A wait for a review counts from the reviewer's own last review, or from when the pull request was opened if they gave none: GitHub's list
  doesn't say when someone was asked. For a reviewer who was asked late, the wait shown is too long.
- A cancelled check stays listed, as cancelled, until the same workflow runs again on that commit, started in the same way. Then that run's
  checks count, even if it had other jobs. A new commit clears it too.
- It names people by their GitHub login, and never asks a bot to act.

## Put it on Cayu Cloud

<!-- new-user-test: skip needs a Cayu Cloud account -->
```bash
uv run cayu cloud login
uv run cayu cloud deploy .
```

A model from Cayu Cloud's Gateway writes the opening. It needs no key, but it is paid for: take `CAYU_PROVIDER` out of
`cayu-cloud.toml` first if you don't want that. Then connect GitHub, through a GitHub App of yours that is
installed on the repositories, and name them. Keep the App's key in `data/`, which git ignores:

<!-- new-user-test: skip needs a Cayu Cloud account and a GitHub App -->
```bash
uv run cayu cloud connections add github-app --name team-github \
  --credential app_id=YOUR_APP_ID --credential private_key=@data/app.private-key.pem
uv run cayu cloud connections bind github team-github --application cayu-digest-starter \
  --repository example/web --repository example/api \
  --scope actions:read --scope checks:read --scope contents:read \
  --scope metadata:read --scope pull_requests:read --scope statuses:read
uv run cayu cloud env set DIGEST_REPOSITORIES=example/web,example/api --application cayu-digest-starter
```

The people you give access to the agent on Cayu Cloud can open its page.

## Checks and license

`uv run --no-sync pytest` and `uv run --no-sync cayu check` need no account; [AGENTS.md](AGENTS.md#working-on-it) lists the rest. To send a change
back, see [CONTRIBUTING.md](CONTRIBUTING.md); to report a security problem, [SECURITY.md](SECURITY.md). Licensed under [Apache-2.0](LICENSE).
