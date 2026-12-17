# mainline

Runs a story handed to a coding agent in Mainline on your own machine, one scenario at a time. A tester agent writes each scenario's steps, which must fail first. A builder agent then makes them pass. Each scenario is committed to trunk once it and the full suite pass.

## Install

```
pip install "mainline-cli[runner]"
```

## Set up a repository

Add a `.mainline.toml` at the root of the repository:

```toml
trunk = "master"                       # the branch scenarios are committed to

[tests]
acceptance = "test/acceptance"         # where the tester puts a scenario's test
naming = "Name each test exactly as its scenario."   # told to the tester word for word
run_one = "bundle exec cucumber {feature} --name {scenario}"   # runs one scenario
run_all = "bundle exec rake"           # runs the full suite
dsl = ["test/dsl/*.rb"]                # the files that define the test DSL's steps
tester_may_edit = ["features/step_definitions"]   # the tester's files; the builder may not change them
folders = ["test", "tests", "spec", "features"]   # all test code: the tester may read it, and the runner checks it
```

Mainline's feature files go in `.mainline/features/`, which the runner adds to the clone's own `.git/info/exclude`, so they are never committed. In `run_one`, `{feature}` is the feature file's path and `{scenario}` the scenario's name, each already quoted for the shell.

## Use it

```
mainline login                     # sign in to Mainline in the browser, once
export ANTHROPIC_API_KEY=...       # read from the environment only, never stored
mainline run                       # claim the next story handed to an agent, and work through it
mainline run --model claude-fable-5-2
mainline run --verbose             # also show the agents' full text as they work
mainline status                    # each scenario of the story in progress: landed, stashed or not started
```

A run shows one line per event. The agents' full text goes in `.mainline/runs/<time>.log`, which git never sees. A run that stops stashes its changes as `mainline: <short id> / <scenario>`, and the next `mainline run` picks the story up where it stopped, skipping scenarios already on trunk. `mainline run --story <id>` picks up a story claimed some other way.

`mainline run` starts only on trunk with nothing uncommitted, and only once everything `[tests]` names is there. It prints what each agent run cost, and the total.

For GitHub Actions and other scripts:

```
mainline scenarios STORY_ID             # put the story's feature file from Mainline in the repository
mainline check-red STORY_ID "Scenario"  # succeeds only while the scenario fails
```

`--server` points any command at another Mainline's MCP address. The default is `https://mainline.dev/mcp`.

See `docs/adr/0001-local-runner.md` for how it works and why.

## The specialist's image

The specialists run in `ghcr.io/mainline-dev/specialist`, built from this repo
for Intel and ARM machines by `.github/workflows/publish.yml` on each push to
master. Mainline's jobs name the image by its digest, so every machine runs the
same build, and the launcher checks its signature before running it.

Anyone can check that an image came from this repo's workflow. First find the
image's digest, the `sha256:` and 64 characters after it:

- the image your machine runs is the `image` in the job your coding agent gets
  from Mainline;
- each image published is named at the top of its run's summary, under
  Actions, "Publish the specialist's image".

Put the whole name in a variable, then check it with
[cosign](https://docs.sigstore.dev/cosign/system_config/installation/):

```
IMAGE=ghcr.io/mainline-dev/specialist@sha256:...
cosign verify "$IMAGE" \
  --certificate-identity https://github.com/mainline-dev/cli/.github/workflows/publish.yml@refs/heads/master \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com
```

Without cosign installed, Docker runs it from cosign's own image:

```
docker run --rm ghcr.io/sigstore/cosign/cosign:v3.1.6 verify "$IMAGE" \
  --certificate-identity https://github.com/mainline-dev/cli/.github/workflows/publish.yml@refs/heads/master \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com
```

It says "The code-signing certificate was verified" when the image was signed
by this repo's workflow on master. To check the commit it was built from too,
add `--certificate-github-workflow-sha` with the commit's full hash, which the
run's summary links to: the check then passes only for that commit.
