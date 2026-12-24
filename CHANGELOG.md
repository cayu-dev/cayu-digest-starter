# Changes

Each version says what changed and how to bring it into a copy you have already made.

## 0.1.2

- The template uses Cayu 0.33.0.
- **A cancelled check stayed listed even when a later run had passed.** Now it goes once the same workflow has run again on that commit, started in
  the same way. Then the later run's checks count.

### In your copy

1. Move to Cayu 0.33.0 as `AGENTS.md` says under "To follow a newer Cayu".
2. If you use a GitHub App, give it the repository permission "Actions", to read, and accept the change where the App is installed. Only then
   add `"actions": "read"` to `READ` in `integrations/github.py`: GitHub refuses a key that asks for more than the App may do. On Cayu
   Cloud, bind the connection again with `--scope actions:read` beside the others. Without this permission a cancelled check stays listed
   as before. With a token from GitHub's command line there is nothing to do.
3. Take over the test about it in `tests/test_github.py`, and the line about cancelled checks in the README if you kept that.

## 0.1.1

- **A GitHub App with the permissions the README named could read nothing.** GitHub asks for "contents" before it says which branch is the
  default. It is in the list now. The digest still reads no files.
- **A digest written again after its worker was lost could hold work that nobody was told of** (the recipes for Slack and email). The
  message in Slack is now brought up to date, and after an email the page says that an earlier version went out, and the next
  digest tells it all again.
- **A missing background file made every digest call the model** ([team-context.md](recipes/team-context.md)). It is now said below the opening.
- **An answer that isn't JSON stopped the digest** ([replace-github.md](recipes/replace-github.md)). Now it is a gap.
- **A check that was only cancelled was called failing.** It is now called cancelled. It stays listed after a later run has passed, and the
  README says why.
- **Someone asked for a second review seemed to have waited since the pull request was opened.** The wait now counts from their own last
  review, and only reviewers whose own time is up are named. When someone was asked for the first time isn't known, and the README
  says so. The reminder in [approval.md](recipes/approval.md) no longer gives a date.
- **Email** ([email.md](recipes/email.md)) can now be sent on port 587 too, which Microsoft 365 needs. Readers no longer see each other's
  addresses, and each email has a date and an ID.
- **One very long line left the Slack message empty.** Now the others are shown.
- **The README's example kept the GitHub App's key where git could commit it.** It is in `data/` now, and git ignores `*.pem`.
- The README says which permission a GitHub App needs when a team is asked for a review.

### In your copy

1. If you use a GitHub App, give it the repository permission "Contents", to read, and accept the change where the App is installed. Then add
   `"contents": "read"` to `READ` in `integrations/github.py`. On Cayu Cloud, bind the connection again with `--scope contents:read` beside
   the others. With a token from GitHub's command line there is nothing to do.
2. If you still read GitHub, take over `open_pull` in `integrations/github.py`, and `OpenPull` and `waiting_for` in `domain/pulls.py`, with
   their tests.
3. If you followed the recipe for Slack, take over `slack_text`, and `update=True` in `post_digest`.
4. If you followed the one for email, take over `integrations/mail.py` and the line in `handle_digest`, which now hands
   `mail_digest` the digest too.
5. If you followed the one for background files, change the lines about `missing` in `write_digest`. If you followed the one that replaces
   GitHub, let your reader turn an answer it can't read into a gap.
6. Add `*.pem` to `.gitignore`, and move a key you keep in the project to `data/`. If git already has it (`git log --all -- '*.pem'` lists
   commits), make a new key for the App and delete the old one on GitHub.

## 0.1.0

The first version.
