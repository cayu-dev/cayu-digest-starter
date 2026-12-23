# Read another source

Use this to read something beside GitHub, and for what to watch for in a tracker, a help desk or a chat channel. If GitHub goes, start with
[replace-github.md](replace-github.md): its steps 2 and 3 show a whole source, with its rule, its reader and its test.

## Add it beside the others

1. Write its rule in `domain/` and its reader in `integrations/`, as in steps 2 and 3 there, and its test. It returns a `SourceRead` with a `name` of its own.
2. Name what to read in `configuration/digest.py`, such as `tracker_team()`, and add it and its key to `.env.example`.
3. In `operations/sources.py`, add its name in `source_names` and its reader in `read_sources`. Every reader gets its own window:

   ```python
   def source_names() -> tuple[str, ...]:
       names, team = repositories(), tracker_team()
       if bool(names) != bool(team):
           raise ValueError("Set both DIGEST_REPOSITORIES and DIGEST_TRACKER_TEAM, or neither.")
       if names:
           connect()
       return (*names, team) if team else ()


   async def read_sources(windows: Mapping[str, Window], now: datetime) -> list[SourceRead]:
       github, team = connect(), tracker_team()
       names = [name for name in windows if name != team]
       issues, *found = await asyncio.gather(
           read_tracker(connect_tracker(), windows[team], now),
           *(read_repository(github, name, windows[name]) for name in names),
       )
       return [*(source_read(repository, now) for repository in found), issues]
   ```

   `test_without_a_connection_everything_is_a_gap` in `tests/test_github.py` sets only one of the two: set both there.
4. Add it to `sample_reads` in `sample/team.py`, and a case to the evals. Say in `TASK` (`prompts/agent.py`) what the new facts are.

The same person can have two names in two tools. List the pairs in "About us" in `guidance.md`, for the words. Merge them in the lists only from a table the
owner wrote, never by guessing.

## "In this status for five days"

The time something was opened, or first started, isn't the time it came into its present status. Look for the history of its states, and use that for `since`.
Then count with `working_days` from `domain/working_days.py`, as `waiting_for` in `domain/pulls.py` does.

In Linear, `stateHistory` has it, and `last: 1` is the present one:

```graphql
query Issues($filter: IssueFilter!, $after: String) {
  issues(filter: $filter, first: 50, after: $after) {
    nodes {
      identifier title url completedAt
      project { name } assignee { displayName }
      stateHistory(last: 1) { nodes { startedAt } }
    }
    pageInfo { hasNextPage endCursor }
  }
}
```

Send it as a `POST` to `/graphql` at `https://api.linear.app`. A personal key goes in the `authorization` header as it is, without "Bearer". Filters are like
`{"team": {"key": {"eq": "ENG"}}, "state": {"type": {"eq": "started"}}}`, and `completedAt` takes `gte` and `lt`. Linear can answer 200 with `errors` in the
body: that is a gap too, as is an answer that isn't JSON. `project` is the item's `group`.

## A search that is behind

Many services find a change only some minutes after it was made. Their documentation says how many. Read finished work only up to that long ago, and hand over where
you stopped, or what was finished in those minutes is never told:

```python
until = window.until - SEARCH_DELAY  # What the service's documentation says.
return SourceRead(name=NAME, done=done, read_to=max(until, window.since))
```

Read open work by listing it, or each piece by its number, rather than by a search.

## A key that runs out

Some services give no lasting key, only one for a few hours or days, in exchange for an ID and a secret. Ask for one at the start of each read, with a
`LocalSlot` that has no key, and build the client for the read from the answer. If that fails it is a gap, and its reason never repeats the answer.

## A chat channel

For incidents or requests in a Slack channel, agree on a sign that one is over, such as a check mark on the message. Everything else is `stuck`, `since` its own time.
Leave its text out: anyone may have written a name in it. With `SlackClient` from `cayu.connectors.slack`:

```python
asked = {"channel": channel, "oldest": f"{window.since.timestamp():.6f}", "inclusive": "true", "limit": "200"}
answer = await slack.call("conversations.history", query=asked)  # Then again with `cursor`, until there is no `next_cursor`.
over = "white_check_mark" in [reaction["name"] for reaction in message.get("reactions", ())]
```

Leave out messages whose `subtype` says that somebody joined, and the like. An incident that is still open has to be found again next time: set `read_to` to the
time of the oldest open one. Slack leaves out the message at `oldest` itself unless `inclusive` is set. What was finished after that message is told once it is over,
since Slack doesn't say when a check mark was added. The app needs `channels:history`, and to be in the channel.

`FakeSlack` tests it without an account. With your reader in place of `read_incidents`:

```python
def test_an_incident_that_is_still_open_is_found_again():
    slack = FakeSlack()  # From cayu.connectors.slack.testing.
    slack.add_channel("incidents", "C1")
    since = datetime.fromtimestamp(float(slack.add_message("C1", "The shop is down")["ts"]), UTC)
    for _ in range(2):
        read = asyncio.run(read_incidents(slack.client(), "C1", Window(since, since + timedelta(hours=9))))
        assert len(read.stuck) == 1 and read.read_to == since
        since = read.read_to
```

## Check with the real one

As in [replace-github.md](replace-github.md). For a search that is behind, finish something, run a preview at once, and see that it comes with a later one.
