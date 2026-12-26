"""The language the runner's tests speak. A world holds a fake Mainline, fake
agents and a fake repository, each standing in for something outside the
runner, and the tests read only what the world says happened."""

from claude_agent_sdk import PermissionResultDeny
from stand_in import KEYS, StandIn

from mainline_cli.guards import Layout, ToolGuard
from mainline_cli.runner import Runner

STORY_ID = "04be01c9-0000-4000-8000-000000000000"


def feature_file(title, scenario_names):
    lines = [f"Feature: {title}", ""]
    for name in scenario_names:
        lines += [
            f"  Scenario: {name}",
            "    Given a shopper with a basket",
            f"    When they {name.lower()}",
            "    Then the order is paid",
            "",
        ]
    return "\n".join(lines)


class FakeMainline:
    def __init__(self):
        self.waiting = []
        self.claimed = []
        self.recorded = []
        self.flagged = []
        self.landed = set()
        self.stashed_scenarios = set()

    def scenario_stashed(self, story, scenario_name):
        return scenario_name in self.stashed_scenarios

    def scenario_landed(self, story, scenario_name):
        return scenario_name in self.landed

    def hand_over(self, story_id, title, scenario_names):
        self.waiting.append({"id": story_id, "title": title, "feature": feature_file(title, scenario_names)})

    def claim(self, remote):
        if not self.waiting:
            return None
        story = self.waiting.pop(0)
        self.claimed.append((story["id"], remote))
        self._feature = story["feature"]
        return {"id": story["id"], "title": story["title"]}

    def feature_file(self, story_id):
        return self._feature

    def resume(self, story_id, title, scenario_names):
        self._feature = feature_file(title, scenario_names)

    def record(self, story_id, what, details):
        self.recorded.append((what, details))

    def flag(self, story_id, reason):
        self.flagged.append(reason)


class FakeRepo:
    """Passes a scenario once the builder has built it, unless told its
    steps already pass."""

    remote = "git@github.com:acme/shop.git"

    def __init__(self, work):
        self.work = work
        self.passing_before_build = set()
        self.builds_fail = False
        self.suite_red = False
        self.commits = []
        self.placed = None
        self.problem = None
        self.stashed = []
        self.changes_by = {}
        self.weakened = []
        self.setup_problem = None
        self.steps = []
        self.current = None
        self.extended = []
        self.advice_text = None
        self.walkthrough = []

    def existing_tests_extended(self):
        return list(self.extended)

    def advice(self):
        return self.advice_text

    def note_walkthrough(self, story, entry):
        self.walkthrough.append(entry)

    def story_in_progress(self):
        return self.current

    def remember_story(self, story):
        self.current = story

    def forget_story(self):
        self.current = None

    def tester_brief(self):
        return {"acceptance": "test", "naming": "", "tester_may_edit": [], "dsl_steps": list(self.steps)}

    def tests_setup_problem(self):
        return self.setup_problem

    def weakened_tests(self):
        return list(self.weakened)

    def existing_tests_changed(self):
        return [change for role, change in self.changes_by.items() if (role, self._last()) in self.work]

    def _last(self):
        return self.work[-1][1] if self.work else None

    def put_away(self, message):
        self.stashed.append(message)

    def not_ready(self):
        return self.problem

    def place_feature(self, story, feature):
        self.placed = feature

    def scenario_passes(self, scenario):
        built = ("builder", scenario.name) in self.work and not self.builds_fail
        return built or scenario.name in self.passing_before_build

    def suite_passes(self):
        return not self.suite_red

    def commit_to_trunk(self, message):
        self.commits.append(message)
        return f"sha{len(self.commits)}"


class FakeAgent:
    def __init__(self, role, work):
        self.role = role
        self.work = work
        self.model = "claude-opus-5-5"
        self.cost_usd = 0.0
        self.briefs = []
        self.changed_tests = []

    def work_on(self, story, scenario, feature, brief=None):
        self.work.append((self.role, scenario.name))
        if brief is not None:
            self.briefs.append(brief)
        return {"model": self.model, "cost_usd": self.cost_usd, "changed_tests": list(self.changed_tests)}


class World:
    def __init__(self):
        self.mainline = FakeMainline()
        self.work = []
        self.repo = FakeRepo(self.work)
        self.tester = FakeAgent("tester", self.work)
        self.builder = FakeAgent("builder", self.work)
        self.output = []

    def story_handed_over(self, scenario_names, title="Shoppers can pay"):
        self.mainline.hand_over(STORY_ID, title, scenario_names)

    def run(self):
        runner = Runner(
            mainline=self.mainline,
            tester=self.tester,
            builder=self.builder,
            repo=self.repo,
            say=self.output.append,
        )
        return runner.run()

    def builder_tries(self, tool_name, tool_input):
        return self._try("builder", tool_name, tool_input)

    def tester_tries(self, tool_name, tool_input):
        return self._try("tester", tool_name, tool_input)

    def _try(self, role, tool_name, tool_input):
        story_id = self.mainline.waiting[0]["id"] if self.mainline.waiting else STORY_ID
        guard = ToolGuard(
            role, Layout.default("/repo"), record=lambda what, details: self.mainline.record(story_id, what, details)
        )
        return "allowed" if guard.check(tool_name, tool_input) is None else "refused"

    def refusals_recorded(self):
        return [details for what, details in self.mainline.recorded if what == "refused"]

    def feature_placed(self):
        """The first line of the feature file put in the repository."""
        return self.repo.placed.splitlines()[0] if self.repo.placed else None

    def put_away(self):
        return list(self.repo.stashed)

    def tester_changes_existing_tests(self, change):
        self.repo.changes_by["tester"] = change

    def builder_changes_existing_tests(self, change):
        self.repo.changes_by["builder"] = change

    def tester_weakens_a_test(self, found):
        self.repo.weakened.append(found)

    def tests_setup_breaks_after_claiming(self, problem):
        self.repo.setup_problem = problem

    def repo_has_dsl_steps(self, steps):
        self.repo.steps = steps

    def steps_briefed_to(self, role):
        return [brief["dsl_steps"] for brief in getattr(self, role).briefs]

    def already_landed(self, scenario_name):
        self.mainline.landed.add(scenario_name)

    def story_in_progress(self, scenario_names, title="Shoppers can pay"):
        self.mainline.resume(STORY_ID, title, scenario_names)
        self.repo.current = {"id": STORY_ID, "title": title}

    def already_stashed(self, scenario_name):
        self.mainline.stashed_scenarios.add(scenario_name)

    def status(self):
        return Runner(
            mainline=self.mainline, tester=self.tester, builder=self.builder, repo=self.repo, say=self.output.append
        ).status()

    def in_progress(self):
        return self.repo.current["id"] if self.repo.current else None

    def existing_tests_gain_lines(self, change):
        self.repo.extended.append(change)

    def tester_gives_reasons(self, reasons):
        self.tester.changed_tests = reasons

    def advice_says(self, text):
        self.repo.advice_text = text

    def walkthrough(self):
        return list(self.repo.walkthrough)

    def flags(self):
        return list(self.mainline.flagged)

    def repo_not_ready(self, problem):
        self.repo.problem = problem

    def said(self, line):
        return line in self.output

    def suite_is_red(self):
        self.repo.suite_red = True

    def builder_leaves_it_failing(self):
        self.repo.builds_fail = True

    def agents_cost(self, tester, builder, model):
        self.tester.cost_usd, self.builder.cost_usd = tester, builder
        self.tester.model = self.builder.model = model

    def commits_recorded(self):
        return [details for what, details in self.mainline.recorded if what == "committed"]

    def agent_runs_recorded(self):
        return [details for what, details in self.mainline.recorded if what == "agent_run"]

    def said_cost_of(self, dollars):
        return any(f"${dollars:.2f}" in line for line in self.output)

    def steps_already_pass(self, scenario_name):
        self.repo.passing_before_build.add(scenario_name)

    def flagged(self):
        """The scenarios each flag of the story names."""
        return [reason["scenario"] for reason in self.mainline.flagged]

    def commits(self):
        return list(self.repo.commits)

    def claimed(self):
        return [story_id for story_id, _ in self.mainline.claimed]

    def work_done(self):
        return list(self.work)


class ScriptedClaude:
    """Stands in for the Agent SDK's client: it asks to use each tool in its
    script, as Claude would, through the hooks and the permission callback,
    then answers with a model and a cost. As in Claude Code, reading and
    searching never ask for permission, so only the hooks see them."""

    NEVER_ASK = frozenset({"Read", "Grep", "Glob"})

    def __init__(self, script, model, cost_usd, prompts, structured=None):
        self.script = script
        self.model = model
        self.cost_usd = cost_usd
        self.prompts = prompts
        self.structured = structured

    def __call__(self, options):
        self.options = options
        return self

    async def __aenter__(self):
        return self

    async def __aexit__(self, *exc):
        return False

    async def query(self, prompt):
        self.prompts.append(prompt)

    async def receive_response(self):
        from claude_agent_sdk import AssistantMessage, ResultMessage, TextBlock, ToolUseBlock

        self.decisions, self.reasons = [], []
        for number, (tool_name, tool_input) in enumerate(self.script):
            yield AssistantMessage(
                content=[ToolUseBlock(id=f"t{number}", name=tool_name, input=tool_input)], model=self.model
            )
            self.decisions.append(await self._ask(tool_name, tool_input))
        closing = getattr(self, "closing", None)
        if closing is None:
            yield AssistantMessage(content=[TextBlock(text="Done.")], model=self.model)
        yield ResultMessage(
            subtype="success",
            duration_ms=1,
            duration_api_ms=1,
            is_error=False,
            num_turns=1,
            session_id="s",
            total_cost_usd=self.cost_usd,
            structured_output=self.structured,
            result=closing,
        )

    async def _ask(self, tool_name, tool_input):
        hook_input = {
            "hook_event_name": "PreToolUse",
            "tool_name": tool_name,
            "tool_input": tool_input,
            "tool_use_id": "t",
            "session_id": "s",
            "transcript_path": "",
            "cwd": "",
        }
        for matcher in (self.options.hooks or {}).get("PreToolUse", []):
            for hook in matcher.hooks:
                answer = await hook(hook_input, "t", {"signal": None})
                if answer.get("hookSpecificOutput", {}).get("permissionDecision") == "deny":
                    self.reasons.append(answer["hookSpecificOutput"]["permissionDecisionReason"])
                    return "refused"
        if tool_name in self.NEVER_ASK:
            return "allowed"
        decision = await self.options.can_use_tool(tool_name, tool_input, None)
        return "refused" if isinstance(decision, PermissionResultDeny) else "allowed"


class AgentWorld:
    """One agent run against a scripted Claude."""

    def __init__(self, role, script=(), model="claude-opus-5-5", cost_usd=0.0, structured=None):
        from mainline_cli.agents import ClaudeAgent
        from mainline_cli.scenarios import scenarios_in

        self.recorded = []
        self.prompts = []
        self.claude = ScriptedClaude(list(script), model, cost_usd, self.prompts, structured)
        self.scenario = scenarios_in(feature_file("Shoppers can pay", ["Pay by card"]))[0]
        self.agent = ClaudeAgent(
            role,
            Layout.default("/repo"),
            model="claude-opus-5-5",
            commands={"scenario": "scripts/scenario_test.sh {scenario}", "suite": "scripts/test.sh"},
            record=lambda story_id, what, details: self.recorded.append((what, details)),
            say=lambda line: None,
            client=self.claude,
        )

    def run(self, brief=None):
        return self.agent.work_on(
            {"id": STORY_ID, "title": "Shoppers can pay"}, self.scenario, "Feature: ...", brief=brief
        )

    def told(self, words):
        return any(words in prompt for prompt in self.prompts)

    def decisions(self):
        return self.claude.decisions

    def refusals_recorded(self):
        return [details for what, details in self.recorded if what == "refused"]

    def told_about_the_scenario(self):
        return any(self.scenario.text in prompt for prompt in self.prompts)

    def model_asked_for(self):
        return self.claude.options.model


class FakeMainlineServer:
    """An MCP server with the tools Mainline gives a coding agent, answering
    as Mainline does: JSON text, and an error when it refuses."""

    def __init__(self):
        import json

        from mcp.server.mcpserver import MCPServer
        from mcp.server.mcpserver.exceptions import ToolError

        self.waiting = []
        self.started = []
        self.scenarios = ["Pay by card"]
        self.repos_seen = {"git@github.com:acme/shop.git"}
        server = MCPServer("mainline")

        @server.tool()
        def claim_next_story(remote: str) -> str:
            if remote not in self.repos_seen:
                raise ToolError(json.dumps({"story": None, "message": "No team's GitHub app can see that repo."}))
            if not self.waiting:
                return json.dumps({"story": None, "message": "No story is waiting for a coding agent."})
            story = self.waiting.pop(0)
            return json.dumps({"story": story, "repo": "acme/shop"})

        @server.tool()
        def start_story(story_id: str) -> str:
            self.started.append(story_id)
            return json.dumps({"id": story_id, "status": "active"})

        @server.tool()
        def get_story(story_id: str) -> str:
            return json.dumps(
                {
                    "id": story_id,
                    "short_id": story_id[:8].upper(),
                    "title": "Shoppers can pay",
                    "status": "active",
                    "scenarios": [],
                }
            )

        @server.tool()
        def get_feature_file(story_id: str) -> str:
            return feature_file("Shoppers can pay", self.scenarios)

        self.server = server

    def hand_over(self, title):
        self.waiting.append({"id": STORY_ID, "short_id": STORY_ID[:8].upper(), "title": title, "scenarios": []})


class MainlineWorld:
    def __init__(self):
        from mainline_cli.mainline import Mainline

        self.fake = FakeMainlineServer()
        self.output = []
        self.log = []
        self.mainline = Mainline(connect=lambda: self.fake.server, say=self.output.append, detail=self.log.append)

    def story_handed_over(self, title="Shoppers can pay"):
        self.fake.hand_over(title)

    def claim(self, remote="git@github.com:acme/shop.git"):
        return self.mainline.claim(remote)

    def started(self):
        return list(self.fake.started)

    def said(self, words):
        return any(words in line for line in self.output)

    def logged(self, words):
        return any(words in line for line in self.log)


def a_job(scenario="Pay by card", without=(), **more):
    """A whole job, as Mainline would make it."""
    job = {
        "capability": "tester",
        "image": "mainline/specialist:0.1.0",
        "story": {"id": STORY_ID, "short_id": "04BE01C9", "title": "Checkout"},
        "scenario": {
            "name": scenario,
            "text": f"Scenario: {scenario}\n  Given a shopper with a basket\n"
            f"  When they {scenario.lower()}\n  Then the order is paid",
        },
        "expected": "One new test that fails because the behaviour is missing.",
        "model": "claude-opus-5-5",
        "plays": [],
        "may_read": ["checks"],
        "may_not_read": [],
        "may_edit": ["checks"],
        "signature": None,
        **more,
    }
    for field in without:
        del job[field]
    return job


def a_builder_job(**parts):
    """A whole job for the builder: it reads the checkout without its git
    history, and changes the code and the wiring behind the checks."""
    return a_job(
        **{
            "capability": "builder",
            "expected": "Every check passes, and no check changed.",
            "may_read": [".", "engine", "checks/wiring"],
            "may_not_read": [".git"],
            "may_edit": ["engine", "checks/wiring"],
            **parts,
        }
    )


def a_reviewer_job(scenarios=("Pay by card",), without=(), **parts):
    """A whole job for the reviewer: it covers the story, so it has every
    scenario and the story's commits, and it may change nothing."""
    job = a_job(
        **{
            "capability": "reviewer",
            "expected": "At most five heads-ups, each with a source.",
            "scenarios": [a_job(scenario=name)["scenario"] for name in scenarios],
            "commits": ["a" * 40],
            "may_read": ["."],
            "may_not_read": [".git"],
            "may_edit": [],
            **parts,
        }
    )
    for field in ("scenario", *without):
        del job[field]
    return job


def a_security_job(**parts):
    """A whole job for the security specialist: it covers what a reviewer's
    does, and it may change nothing either."""
    return a_reviewer_job(
        **{"capability": "security", "expected": "Security findings for the story, and nothing changed.", **parts}
    )


def a_refactorer_job(step="suggest", without=(), **parts):
    """A whole job for one of the refactorer's steps. Both name the code it
    may tidy. Only a suggestion has the story's scenarios and commits."""
    job = a_builder_job(
        **{"capability": "refactorer", "step": step, "expected": "Tidier code, and a green suite.", **parts}
    )
    if step == "suggest":
        job.update(scenarios=[job["scenario"]], commits=["a" * 40])
    for field in ("scenario", *without):
        del job[field]
    return job


class SpecialistWorld:
    """One run of the specialist on a job, in a made-up working folder,
    against a stand-in for its model provider."""

    def __init__(self, root):
        import pathlib

        self.root = pathlib.Path(root).resolve()
        self.work = self.root / "work"
        self.work.mkdir()
        self.job_file = self.root / "job.json"
        self.provider = StandIn()
        self.waits = []
        self.output = []
        self.code = None
        self.note_file = None
        self.lint_file = None
        self.failure_file = None
        self.diff_text = ""
        self.at = None
        self.job()

    def folder_with(self, files):
        for path, text in files.items():
            (self.work / path).parent.mkdir(parents=True, exist_ok=True)
            (self.work / path).write_text(text)

    def beside_the_folder(self, files):
        for path, text in files.items():
            (self.root / path).parent.mkdir(parents=True, exist_ok=True)
            (self.root / path).write_text(text)

    def job(self, **parts):
        import json

        self.job_file.write_text(json.dumps(a_job(**parts)))

    def builder_job(self, **parts):
        import json

        self.job_file.write_text(json.dumps(a_builder_job(**parts)))

    def reviewer_job(self, **parts):
        import json

        self.job_file.write_text(json.dumps(a_reviewer_job(**parts)))

    def security_job(self, **parts):
        import json

        self.job_file.write_text(json.dumps(a_security_job(**parts)))

    def refactorer_job(self, **parts):
        import json

        self.job_file.write_text(json.dumps(a_refactorer_job(**parts)))

    def diff(self, text):
        """The story's diff, as the launcher hands it over."""
        self.diff_text = text

    def checkout_is_at(self, commit):
        self.at = commit

    def reviewer_leaves(self, heads_up, quote, reason="It matters.", code=None, scenario=None, play=False):
        """The reviewer leaves a heads-up that quotes a file, a scenario or
        one of its plays."""
        kind = "code" if code else "scenario" if scenario else "play"
        self.provider.hands_in = self.provider.hands_in or {"heads_ups": []}
        self.provider.hands_in["heads_ups"].append(
            {"heads_up": heads_up, "reason": reason, "source": kind, "where": code or scenario or "", "quote": quote}
        )

    def security_finds(self, problem, scenario="", code="engine/pay.txt", quote="takes the money"):
        """The security specialist hands in a problem in the code, and says
        which scenario it is in, or nothing when it is in none."""
        self.reviewer_leaves(problem, code=code, quote=quote)
        self.provider.hands_in["heads_ups"][-1]["scenario"] = scenario

    def heads_ups(self):
        """What each heads-up in the answer says."""
        return [left["heads_up"] for left in self.answer()["heads_ups"]]

    def sources(self):
        return [left["source"] for left in self.answer()["heads_ups"]]

    def reviewer_ran(self):
        return bool(self.provider.requests)

    def refactorer_suggests(self, refactoring, path, quote, what="Tidy it.", reason="It matters."):
        self.provider.hands_in = self.provider.hands_in or {"refactorings": []}
        self.provider.hands_in["refactorings"].append(
            {"refactoring": refactoring, "what": what, "reason": reason, "path": path, "quote": quote}
        )

    def suggestions(self):
        """The name of each refactoring in the answer."""
        return [each["refactoring"] for each in self.answer()["refactorings"]]

    def developer_picks(self, refactoring, path, line, what="Tidy it.", reason="It matters."):
        """The developer's pick, handed over as the refactorer suggested it."""
        import json

        self.note(json.dumps({"refactoring": refactoring, "what": what, "reason": reason, "path": path, "line": line}))

    def refactorer_finishes(self, done, said):
        self.provider.hands_in = {"done": done, "said": said}

    def note(self, words):
        """A note handed over beside the job."""
        self.note_file = self.root / "note.txt"
        self.note_file.write_text(words)

    def linter_said(self, words):
        """What the linter said about the specialist's last run."""
        self.lint_file = self.root / "lint.txt"
        self.lint_file.write_text(words)

    def suite_said(self, words):
        """How the tester's own test failed, as the suite told it."""
        self.failure_file = self.root / "failure.txt"
        self.failure_file.write_text(words)

    def note_is_missing(self):
        self.note_file = self.root / "no_such_note.txt"

    def reviewer_hands_in_only_when_reminded(self):
        self.provider.reminded = 0

    def reviewer_finds_nothing(self):
        self.provider.hands_in = {"heads_ups": []}

    def tester_will_try(self, tool_name, tool_input):
        """One call of one of its tools. Give {folder} for the full path of
        the folder it works in."""
        asked = {
            key: value.replace("{folder}", str(self.work)) if isinstance(value, str) else value
            for key, value in tool_input.items()
        }
        self.provider.script.append((tool_name, asked))

    def tester_was(self):
        """Whether each thing the tester tried was allowed or refused."""
        uses = [number for number, line in enumerate(self.output) if " uses " in line and "uses hand_in" not in line]
        return ["refused" if " was refused: " in self.output[number + 1] else "allowed" for number in uses]

    def told_after_each_try(self):
        return self.provider.answers

    def model_serves(self, model, tokens_in, tokens_out):
        """The model the provider says it ran, and the tokens of each turn."""
        self.provider.serves = model
        self.provider.usage = {"input_tokens": tokens_in, "output_tokens": tokens_out}

    def tokens_cached(self, read, written):
        self.provider.usage.update(cache_read_input_tokens=read, cache_creation_input_tokens=written)

    def each_turn_costs(self, dollars):
        """What the provider itself says each turn cost."""
        self.provider.usage["cost"] = dollars

    def provider_answers_first_with(self, *statuses):
        self.provider.first = list(statuses)

    def waited(self):
        """The seconds waited before each time the provider was asked again."""
        return self.waits

    def model_runs_out_of_room(self):
        self.provider.cut_short = True

    def tester_will_garble_a_call(self, tool_name):
        self.provider.script.append((tool_name, '{"file_path": "chec'))

    def model_closes_with(self, words):
        self.provider.closing = words

    def tester_was_given(self):
        """The tools the model was given."""
        return self.provider.tools()

    def showed(self, tool_name, words):
        """Whether the run's output has a line for that tool with those words."""
        return any(tool_name in line and words in line for line in self.output)

    def run(self, capability, env=None):
        from mainline_cli.specialist import main

        env = {name: f"key-for-{provider}" for provider, name in KEYS.items()} if env is None else env
        note = [] if self.note_file is None else ["--note", str(self.note_file)]
        at = [] if self.at is None else ["--at", self.at]
        lint = [] if self.lint_file is None else ["--lint", str(self.lint_file)]
        failure = [] if self.failure_file is None else ["--failure", str(self.failure_file)]
        self.code = main(
            [capability, str(self.job_file), *note, *lint, *failure, *at],
            env=env,
            cwd=str(self.work),
            say=self.output.append,
            post=self.provider.post,
            sleep=self.waits.append,
            diff=self.diff_text,
        )

    def asked(self):
        """Each provider and model that was asked for anything."""
        return sorted({(provider, body["model"]) for provider, body in self.provider.requests})

    def tester_worked_on(self):
        """The scenario the tester was told to work on, if it ran."""
        told = "Work on this scenario only:\n\nScenario: "
        asked = self.provider.question() if self.provider.requests else ""
        return [asked.split(told, 1)[1].splitlines()[0]] if told in asked else []

    def tester_was_told(self, words):
        return bool(self.provider.requests) and words in self.provider.question()

    def tester_was_instructed(self, words):
        """Whether the words are in what a tester is told before its job."""
        return bool(self.provider.requests) and words in str(self.provider.instructions())

    def holds(self, path):
        there = self.work / path
        return there.read_text() if there.exists() else None

    def said(self, words):
        return any(words in line for line in self.output)

    def answer(self):
        """The run's answer, for whoever started it."""
        import json

        return json.loads(self.output[-1])

    def instructions(self):
        """What the specialist is told about its role, before its job."""
        return self.provider.instructions()

    def model_saw(self, words):
        """Whether the words reached the model at all, in any request."""
        import json

        return words in json.dumps([body for _, body in self.provider.requests])

    refactorer_ran = reviewer_ran
    refactorer_will_try = tester_will_try
    refactorer_was = tester_was
    refactorer_was_given = tester_was_given
    refactorer_was_told = tester_was_told
    reviewer_will_try = tester_will_try
    reviewer_was = tester_was
    reviewer_was_given = tester_was_given
    reviewer_was_told = tester_was_told
    security_ran = reviewer_ran
    security_will_try = tester_will_try
    security_was = tester_was
    security_was_given = tester_was_given
    security_was_told = tester_was_told
    security_was_instructed = tester_was_instructed
    security_finds_nothing = reviewer_finds_nothing
    builder_will_try = tester_will_try
    builder_was = tester_was
    builder_was_given = tester_was_given
    builder_worked_on = tester_worked_on
    builder_was_told = tester_was_told


class JobWorld:
    """A job file beside a made-up checkout, and what the launcher is told
    to do with them."""

    def __init__(self, root):
        import pathlib

        self.root = pathlib.Path(root).resolve()
        self.checkout = self.root / "checkout"
        self.job_file = self.root / "job.json"
        self.output = []
        self.code = None
        self.not_in_git = []

    def git_does_not_track(self, paths):
        """What git says it doesn't track: a folder it tracks nothing in
        ends in a slash."""
        self.not_in_git = paths

    def link(self, path, to):
        (self.checkout / path).symlink_to(to)

    def checkout_with(self, paths):
        for path in paths:
            (self.checkout / path).parent.mkdir(parents=True, exist_ok=True)
            (self.checkout / path).write_text("x")

    def job(self, **parts):
        import json

        self.job_file.write_text(json.dumps(a_job(**parts)))

    def builder_job(self, **parts):
        import json

        self.job_file.write_text(json.dumps(a_builder_job(**parts)))

    def reviewer_job(self, **parts):
        import json

        self.job_file.write_text(json.dumps(a_reviewer_job(**parts)))

    def security_job(self, **parts):
        import json

        self.job_file.write_text(json.dumps(a_security_job(**parts)))

    def refactorer_job(self, **parts):
        import json

        self.job_file.write_text(json.dumps(a_refactorer_job(**parts)))

    def _run(self, argv, **given):
        from mainline_cli.specialist import main

        self.output = []
        self.code = main(argv, say=self.output.append, **given)

    def ask_for_mounts(self):
        """The checkout is at one path on the developer's machine and seen
        at another by whoever works the mounts out."""
        self._run(
            [
                "mounts",
                str(self.job_file),
                "--checkout",
                "/home/dev/shop",
                "--seen-at",
                str(self.checkout),
                "--hide-untracked",
            ],
            untracked="".join(f"{path}\0" for path in self.not_in_git),
        )

    def ask_for_mounts_as_an_older_launcher(self):
        self._run(["mounts", str(self.job_file), "--checkout", "/home/dev/shop", "--seen-at", str(self.checkout)])

    def ask_for_commits(self):
        self._run(["commits", str(self.job_file)])

    def _mounts(self):
        """Each mount, as Docker reads it: a line of comma-separated values."""
        import csv

        for flag, value in zip(self.output, self.output[1:]):
            if flag == "--mount":
                yield dict(part.partition("=")[::2] for part in next(csv.reader([value])))

    def mounted(self):
        """Each path of the checkout the container is given, and whether it
        may write there."""
        given = {}
        for mount in self._mounts():
            if mount.get("source", "").startswith("/home/dev/shop/"):
                path = mount["source"].removeprefix("/home/dev/shop/")
                assert mount["target"] == f"/work/{path}"
                given[path] = "read" if "readonly" in mount else "write"
        return given

    def _covered(self, **by):
        return sorted(
            mount["target"].removeprefix("/work/")
            for mount in self._mounts()
            if "readonly" in mount and by.items() <= mount.items()
        )

    def masked(self):
        """The folders covered by an empty one."""
        return self._covered(type="tmpfs")

    def blanked(self):
        """The files covered by an empty one."""
        return self._covered(type="bind", source="/dev/null")

    def check_changes(self, paths):
        self._run(["check", str(self.job_file)], changed="".join(f"{path}\n" for path in paths))

    def image(self):
        """The image the launcher is told to run, after the mounts."""
        return self.output[-2] if len(self.output) > 1 else None

    def capability(self):
        """The capability the launcher is told to run, on the last line."""
        return self.output[-1] if self.output else None

    def said(self, words):
        return any(words in line for line in self.output)


class FilesWorld:
    """A specialist's working folder with a folder beside it, and what the
    specialist's own file tools say when asked, as the model would ask
    them."""

    def __init__(self, root):
        import pathlib

        self.root = pathlib.Path(root).resolve()
        self.work = self.root / "work"
        self.work.mkdir()
        self.refused = None

    def holds(self, path):
        return (self.work / path).read_bytes().decode()

    def lock_the_folder(self):
        """Nothing can be added to the working folder or taken from it, as
        when it is mounted read-only with one file in it writable."""
        self.work.chmod(0o555)

    def unlock_the_folder(self):
        self.work.chmod(0o755)

    def _write(self, base, files):
        for path, text in files.items():
            (base / path).parent.mkdir(parents=True, exist_ok=True)
            (base / path).write_text(text)

    def folder_with(self, files):
        self._write(self.work, files)

    def beside_it(self, files):
        self._write(self.root, files)

    def link(self, path, to):
        (self.work / path).parent.mkdir(parents=True, exist_ok=True)
        (self.work / path).symlink_to(self.root / to)

    def _ask(self, ask):
        from mainline_cli.files import Folder, Refused

        try:
            self.answer, self.refused = ask(Folder(str(self.work))), False
        except Refused as refused:
            self.answer, self.refused = str(refused), True
        return [] if self.refused else self.answer.splitlines()

    def listed(self, folder="."):
        return self._ask(lambda mine: mine.listing(folder))

    def found(self, pattern, folder="."):
        found = self._ask(lambda mine: mine.search(pattern, folder))
        return [] if found == ["Nothing matches."] else found

    def read(self, path, start=1):
        return self._ask(lambda mine: mine.read(path, start))

    def write(self, path, content):
        self._ask(lambda mine: mine.write(path, content))

    def edit(self, path, old, new):
        self._ask(lambda mine: mine.edit(path, old, new))
