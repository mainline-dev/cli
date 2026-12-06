# 1. A local runner for stories handed to a coding agent

Date: 2026-12-06

## Status

Accepted

## Context

A team member hands a story to a coding agent from its card in Mainline. Someone has to run that agent: claim the story, write its tests, build it and land it on trunk. This repository holds the command that does it on the team member's own machine, so the work is paid for with their own API key.

## Decisions

1. **Python, using `claude-agent-sdk`.** The Agent SDK has no Ruby version. The hosted agent plane in Mainline stays Ruby, per Mainline's ADR 0013.
2. **One `mainline` command.** It installs from PyPI as `mainline-cli`, because `mainline` is taken there. `mainline run` runs a story. Fetching a story's scenarios and checking that new steps fail before any code is written are commands of their own, so GitHub Actions can call them later.
3. **Mainline only through its MCP tools.** The runner uses the same MCP tools any coding agent would use, such as claiming a story and reading its feature file. Another runner can take its place later without anything in Mainline changing.
4. **Two agents, each kept to its own files.** The tester may not read source outside the tests and feature files. The builder may not edit feature files or step definitions. Both rules are enforced in `can_use_tool`, and each refused attempt is recorded in the story's history.
5. **Scenarios come from Mainline.** The runner works from the feature file Mainline gives it, never the copy in the repository.
6. **One scenario at a time.** A scenario is committed to trunk only once it passes and so does the full suite.
7. **The API key stays in the environment.** The runner reads `ANTHROPIC_API_KEY` from the environment only. It never writes it to disk or to any log.
8. **Model.** The default model is `claude-opus-5-5`, and `--model` overrides it (for example `--model claude-fable-5-2`). Every run records the model and its version in the story's history, and prints its cost.

## Choices made while building (Claude's, for Nat to confirm)

- **Repository settings in `.mainline.toml`.** The commands that run one scenario and the full suite, and where the feature files, step definitions and tests live, differ from repository to repository, so each repository says so in this file.
- **History goes to the terminal until Mainline can take it.** Mainline has no MCP tool yet that writes to a story's history or flags a story. Until it has, the runner prints what it would record and carries on. Everything it records goes through one function, so moving it into Mainline changes one place.
- **Signing in through the browser.** As the Claude Code plugin does, by OAuth with the client ID `<server>/oauth/clients/cli.json`, a document each Mainline serves itself. The sign-in is kept in the operating system's keychain, per server, never in a file.
- **Read-only tools ask too.** Claude Code reads and searches without asking for permission, so `can_use_tool` would never see them. A PreToolUse hook asks the same guard about every tool call, and `can_use_tool` asks again for calls that do ask.
- **Commits stay local.** The runner commits to trunk in the clone; the person pushes.
- **Tests run on the host with `uv`.** `uv run pytest` and `uv run ruff check`. Nothing here needs a database, so there is no Docker stack.

## Consequences

- Story 04BE01C9 stays open until Mainline has tools to write history and flag a story, because three of its scenarios record into Mainline.
- Each run spends the team member's API credit, and the runner prints what each run cost.
