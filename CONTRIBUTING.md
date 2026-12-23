# Contributing

Bug reports, fixes and small improvements are welcome. For anything larger, open an issue first so that
we can agree on it before you spend time.

This is a template: people copy it and make it their own. A change belongs in the code when most teams would want
it. A feature only some need, such as a chat service or another source, belongs in a recipe in [recipes/](recipes/). Follow a recipe
yourself, in a copy, before you send it.

## Before you open a pull request

```bash
uv sync
uv lock --check
uv run --no-sync pytest
uv run --no-sync cayu check --fail-on warning
uv run --no-sync cayu eval run   # with CAYU_PROVIDER unset, or it calls a paid model
```

If you changed `web/src`, rebuild the page and commit `web/static`, which is what the server serves. You
need Node 24:

```bash
npm --prefix web ci
npm --prefix web run lint
npm --prefix web run build
npm --prefix web/e2e ci
(cd web/e2e && npx playwright install chromium)
npm --prefix web/e2e test
```

- Facts are worked out in `domain/`, in code, with a test. The model writes sentences and nothing else.
- Tests and examples use made-up names such as `example/web`, and never call GitHub or a model.
- `domain/digest.py`, `operations/digest.py` and their tests know nothing about GitHub. What does belongs in `domain/pulls.py`,
  `integrations/github.py` or `operations/sources.py`.
- What can't be read is shown as a gap. An empty list means that nothing was found.
- Don't add settings to suit more teams: the owner edits the code. Don't add limits nobody chose.
- Say in the pull request what you checked and what you didn't.

By contributing you agree that your work is licensed under [Apache-2.0](LICENSE).
