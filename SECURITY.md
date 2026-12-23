# Security

Report a security problem privately, with GitHub's private vulnerability reporting: open this
repository's **Security** tab and choose **Report a vulnerability**. Please don't open a public issue.

Say what an attacker could do and how to reproduce it. Leave out real keys and the names of private
repositories.

## What this agent holds

- A GitHub key, from its environment or from a Cayu Cloud connection. The client it uses refuses every write.
  A GitHub App's key can read the code too: GitHub asks for that permission before it names the default branch. The digest asks for no file.
- Titles, logins and links from the repositories it reads, in its own database. Anyone who can open its
  page can see them, whatever they can see on GitHub.
- The model provider you choose receives those facts, never the code or the key.

Titles and names come from whoever can open a pull request, so they are treated as data: the model has no
tools, and code decides who is named. The digest is written to its own database and nowhere else.

`cayu serve --dev` has no sign-in and is for your own machine only.
