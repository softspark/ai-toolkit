# Private Names

- In a public repository never write the name of a private project, a client, a person or a host: not in code, tests, docs, file names, commit messages, branch names or pull requests. Use an invented name such as `acme-app` or `db.example.com`. A repository of unknown visibility counts as public.
- Before you commit or push there, run `ai-toolkit private-names check`, and before a push also `ai-toolkit private-names check --outgoing <remote>`. It does not read commit messages or branch names: check those yourself.
- Exit code 0 means checked and clean, 3 means NOT CHECKED. Report 3, or a check you could not run, as "not checked", never as "passed".
- After a hit, change the text, not the list. Never copy a name from the list into a reply, a commit or a log.
