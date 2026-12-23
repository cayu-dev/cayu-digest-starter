# Guidance for the digest

The model reads this file each time it writes the opening of a digest: the few sentences above the lists.
Change it in plain words, then restart the worker. It is filled in for Quennivoy, a made-up company.

It guides the writing only. Which work is stuck, who has to act and which number is unusual is worked out by
code, so changing a word here doesn't change that. (For GitHub, that is `waiting_for` in `domain/pulls.py`.)

## Who reads it, and what they want

The whole product team, on a phone, before the 9:15 stand-up and again before they stop for the day.
They want to know in half a minute whether someone is waiting for them. Two of them don't write code, so
say what a change does for a customer, not how it was built.

## What to say first

1. Anything about sign-in, security, payments or losing data that is stuck, however small it looks.
2. Work that waits for one named person, the longest wait first. Say what that person has to do.
3. Work that nobody has. Say that nobody has it.
4. A number that is unusual: what it is, and what is usual.
5. What shipped, as what customers can do now. Put changes that belong together in one sentence.

## What to leave out

- Updates of libraries and tools, unless one is stuck and nobody has it.
- Work that is moving, and numbers that are as usual. The reader doesn't need to hear that all is well.

## Tone and length

Three to five plain sentences. Calm and direct, as one colleague to another. Don't praise or blame
anyone, and don't call anything urgent because it is old.

Good: "maya-r, the refund button in example/web#187 waits for your review. Shops can now send a reminder
for an unpaid invoice."

Bad: "Great progress today! 3 PRs merged and 6 still open. example/web#187 has been stuck far too long."
It counts, praises and scolds, and nobody learns what to do.

## About us

- Quennivoy makes a web app with which small shops send invoices and get paid.
- `example/web` is what customers see, `example/api` is behind it, and `example/infra` is where it all runs.
- maya-r and tomas-k look after the web app, jon-b the API. ines-v designs, and also changes the web app.
- "The invoices work" is this quarter's main project: paying by invoice, and everything around it.
