# Leave things out

Use this when something shouldn't be in the digest: a bot's pull requests, a customer's name, work with a certain label.

## Ask first

- Is it noise, or must nobody see it? Noise can go in one line of `guidance.md` ("What to leave out"), but the lists still show it. What nobody may see
  has to be dropped in code, where it is read.
- Is there an exception? "No bots, but failing security updates" is common.

## Private details never leave the source

A digest is kept in the database, shown on the page, given to the model and maybe sent. So drop the detail where the source is read, not
where it is shown:

1. Don't put it in the item. Leave `title` out: the page and the messages then show `ref` and `group`. If people need a hint, use something
   chosen from a list, such as a topic, as the `group`. Free text can hold a name.
2. Keep it out of `ref`, `url`, `why` and the reason of a `Gap`. An error from a service can repeat what was asked.
3. In the service, give the key as little as possible to read.
4. Test it: put a made-up name in every text field of the fake answer, and check that it is nowhere in the result.

   ```python
   assert "Rosa Marlowe" not in repr(read)
   ```

Say in `guidance.md`, under "What to leave out", that the facts don't have it.

## Bots, with an exception

For GitHub. Give `OpenPull` in `domain/pulls.py` a field `labels: tuple[str, ...] = ()`, and pass `labels=pull.labels` in `open_pull`
(`integrations/github.py`). Then at the top of `waiting_for`:

```python
    if pull.draft or (pull.author.endswith("[bot]") and not ("security" in pull.labels and pull.failed_checks)):
        return None
```

Merges are in `_merged` (`integrations/github.py`): add `and not pull.author.endswith("[bot]")` to its last condition. Ask which label
their security updates carry: Dependabot adds the ones its configuration names.

A bot's pull request waits for nobody (`people` drops bots), so one that is let through shows under "Nobody has it" until someone is assigned.

Add two cases to `tests/test_pulls.py`, and change the one there with `updates[bot]`:

```python
        ({"failed_checks": ("test",), "author": "updates[bot]"}, None),
        ({"failed_checks": ("test",), "author": "updates[bot]", "labels": ("security",)}, Waiting("failing checks: test", (), OPENED)),
```

The made-up company has a bot's pull request too: take it out of `sample/team.py`, or give it the label. The eval's `BRIEF` names it.

## Check with the real one

Read once, and look at the page with the owner. Ask what is there that shouldn't be, and count with them what was left out.
