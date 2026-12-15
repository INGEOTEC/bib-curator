**This command runs in opencode.** Read what follows as part of the instructions below, and where it differs from them, it wins:

- Here the bib-curator commands are typed `/bib-curator/<name>`, not `/bib-curator:<name>`. Wherever the instructions below, the skill, or the output of the CLI say `/bib-curator:<name>`, tell the user `/bib-curator/<name>`.
- The tool that asks the user a question is called `question` here.
- API keys are read from the user's `~/.config/bib-curator/credentials.json` as well as the environment, because opencode's server does not see the terminal's environment; the user sets them in their own terminal with `bib-curator keys set NAME`. Never ask for, read or write a key.
