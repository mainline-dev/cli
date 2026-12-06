"""The language the runner's tests speak. A world holds a fake Mainline, fake
agents and a fake repository, each standing in for something outside the
runner, and the tests read only what the world says happened."""

import asyncio

from claude_agent_sdk import PermissionResultDeny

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

    def work_on(self, story, scenario, feature):
        self.work.append((self.role, scenario.name))
        return {"model": self.model, "cost_usd": self.cost_usd}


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
        guard = ToolGuard(role, Layout.default("/repo"), record=lambda what, details: self.mainline.record(story_id, what, details))
        decision = asyncio.run(guard.can_use_tool(tool_name, tool_input, None))
        return "refused" if isinstance(decision, PermissionResultDeny) else "allowed"

    def refusals_recorded(self):
        return [details for what, details in self.mainline.recorded if what == "refused"]

    def feature_placed(self):
        """The first line of the feature file put in the repository."""
        return self.repo.placed.splitlines()[0] if self.repo.placed else None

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
