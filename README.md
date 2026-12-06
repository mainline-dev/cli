# mainline

Runs a story handed to a coding agent in Mainline on your own machine, one scenario at a time. A tester agent writes each scenario's steps, which must fail first. A builder agent then makes them pass. Each scenario is committed to trunk once it and the full suite pass.

## Install

```
pip install mainline-cli
```

## Set up a repository

Add a `.mainline.toml` at the root of the repository:

```toml
trunk = "master"                       # the branch scenarios are committed to
scenario = "bundle exec cucumber {feature} --name {scenario}"   # runs one scenario
suite = "bundle exec rake"             # runs the full suite

# Optional, with these defaults:
steps = "features/step_definitions"    # the builder may not change these; a list of folders also works
tests = ["features", "test", "tests", "spec"]   # all the tester may read or write
```

Mainline's feature files go in `.mainline/features/`, which the runner adds to the clone's own `.git/info/exclude`, so they are never committed. In `scenario`, `{feature}` is the feature file's path and `{scenario}` the scenario's name, each already quoted for the shell.

## Use it

```
mainline login                     # sign in to Mainline in the browser, once
export ANTHROPIC_API_KEY=...       # read from the environment only, never stored
mainline run                       # claim the next story handed to an agent, and work through it
mainline run --model claude-fable-5-2
```

`mainline run` starts only on trunk with nothing uncommitted. It prints what each agent run cost, and the total.

For GitHub Actions and other scripts:

```
mainline scenarios STORY_ID             # put the story's feature file from Mainline in the repository
mainline check-red STORY_ID "Scenario"  # succeeds only while the scenario fails
```

`--server` points any command at another Mainline's MCP address. The default is `https://mainline.dev/mcp`.

See `docs/adr/0001-local-runner.md` for how it works and why.
