# A second digest for other readers

Use this when two groups want different things from the same work: the team wants what waits for them, the leads want what is at
risk on Friday, the founders want five lines.

## Ask first

- What would each group do after reading theirs? If the answer is the same, one digest is better.
- When does each want it, and where does it arrive?
- May everyone who can open the page see both? The page shows every digest to all of them. If not, make a second copy of this project, with
  its own name in `cayu-cloud.toml` and its own people.

## Steps

1. In `configuration/digest.py`, one more entry:

   ```python
   DIGESTS = {
       "digest": {"schedule": "0 9 * * MON-FRI", "guidance": "guidance.md"},
       "leads": {"schedule": "0 16 * * FRI", "guidance": "guidance-leads.md"},
   }
   ```

2. Write `guidance-leads.md`, with the same headings as `guidance.md`, and add it to `body_paths` in `cayu-objectives.toml`.

That is a whole second digest: its own schedule, opening, preview and place to go on from, in the same worker and under the same budget.
The page gets a button for each. A digest every Friday covers the whole week, whatever the daily one told.

If they need more than other words:

- **Another place to arrive.** Where [slack.md](slack.md) or [email.md](email.md) sends in `handle_digest`, choose by `task.type`:

  ```python
      channel = {"digest": slack_channel(), "leads": leads_channel()}[task.type]
  ```

- **Fewer facts.** What a reader must not see never goes to the model that writes for them. In `_brief`, in place of the line that sets `facts`:

  ```python
      given = brief_facts(digest)
      if name == "leads":
          given["stuck"] = [{key: item[key] for key in ("why", "waited")} for item in given["stuck"]]
      facts = json.dumps(given, ensure_ascii=False)
  ```

  For people outside the team, send `outside_text` from [email.md](email.md), without an opening.
- **Other sources.** Give `source_names` and `read_sources` (`operations/sources.py`) the digest's `name` as well, and choose there. The two calls in
  `write_digest` pass it. `_told_already`, `ensure_schedules` and `run_worker` only ask whether anything is set.

In `evals/agent.py`, add a case for each reader, with the digest's name as `agent_name`.

## Test it without an account

`tests/test_agent.py` already runs two digests side by side. To see yours:

```bash
uv run cayu worker digest --until-idle
uv run cayu serve --dev
uv run cayu task create leads --operation-id try-1       # in another terminal, for a new preview
```

## Check with the real one

It costs one more model call for each digest. Show each group a preview, and ask what they would leave out.
