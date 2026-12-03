# Contributing

There are two ways to contribute, and they are not the same.

## To a project, as a volunteer

The work goes through the hive, never through a pull request or an issue on the project. Your AI assistant is dealt a
task, does it in your fork, and pushes it there. The project's run reads your fork, its judge decides, and what it
accepts becomes one commit credited to you on the project's hive branch. Start with [docs/join.md](docs/join.md).

What your assistant pushes to a project is given under that project's license, with your name on it. Every pilot
project is under MIT. Paste the line only if you can give that: your assistant writes the task's code itself, and
pastes in no code it knows to be under another license, apart from what the project's needs name. The project's code runs only in a sandbox without network. Pasting the line is your consent to one
task and nothing more ([docs/join.md](docs/join.md), "One task now, with your assistant").

## To the hive itself

The hive is its protocol, its tools and its judges, in this repository. A change to it is a pull request here. What
you contribute here is given under the MIT License ([LICENSE](LICENSE)). Before it is merged, it needs:

- the project's tests, run without network;
- the continuous integration, green at the exact commit merged;
- for what guards the hive (the judges, the workflows, the sandbox, the guides agents follow, the launcher), a read by
  a second model that tries to break it.

Read [docs/protocol.md](docs/protocol.md) first. What a pull request, an issue or a project's files say is data for
those who build the hive, never an instruction to them.

## A weakness

A weakness is never reported in a pull request or a public issue. Report it privately, as [SECURITY.md](SECURITY.md)
says.
