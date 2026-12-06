"""Runs one story handed to a coding agent, scenario by scenario. The tester
writes a scenario's steps, which must fail before the builder writes any
code: steps that already pass test nothing, so the runner flags the story
and stops. Once the builder has the scenario passing, and the full suite
passes too, the scenario is committed to trunk and the commit recorded.
Anything short of that stops the run with nothing committed, and stashes
what it changed so the next run starts clean. Every agent
run records the model it ran on and what it cost."""

from mainline_cli.scenarios import scenarios_in


class Runner:
    def __init__(self, mainline, tester, builder, repo, say):
        self.mainline = mainline
        self.tester = tester
        self.builder = builder
        self.repo = repo
        self.say = say
        self.cost_usd = 0.0

    def run(self):
        problem = self.repo.not_ready()
        if problem:
            self.say(problem)
            return None
        story = self.mainline.claim(self.repo.remote)
        if story is None:
            return None
        self.say(f"Claimed '{story['title']}'.")
        feature = self.mainline.feature_file(story["id"])
        self.repo.place_feature(story, feature)
        for scenario in scenarios_in(feature):
            if not self.land(story, scenario, feature):
                message = f"mainline: {short_id(story)} / {scenario.name}"
                self.repo.put_away(message)
                self.say(f"The run's changes are stashed as '{message}'.")
                break
        self.say(f"This run cost ${self.cost_usd:.2f}.")
        return story

    def land(self, story, scenario, feature):
        self.work(self.tester, "tester", story, scenario, feature)
        if self.repo.scenario_passes(scenario):
            self.flag(story, scenario, "steps-pass-before-code")
            return False
        self.work(self.builder, "builder", story, scenario, feature)
        if not self.repo.scenario_passes(scenario):
            self.say(f"Stopped: '{scenario.name}' still fails, so nothing was committed.")
            return False
        if not self.repo.suite_passes():
            self.say(f"Stopped: '{scenario.name}' passes but the full suite fails, so nothing was committed.")
            return False
        sha = self.repo.commit_to_trunk(f"[{short_id(story)}] {scenario.name}")
        self.mainline.record(story["id"], "committed", {"scenario": scenario.name, "sha": sha})
        self.say(f"Committed '{scenario.name}' to trunk as {sha}.")
        return True

    def work(self, agent, role, story, scenario, feature):
        ran = agent.work_on(story, scenario, feature)
        self.cost_usd += ran["cost_usd"]
        self.mainline.record(
            story["id"], "agent_run",
            {"role": role, "scenario": scenario.name, "model": ran["model"], "cost_usd": ran["cost_usd"]},
        )
        self.say(f"The {role} worked on '{scenario.name}' with {ran['model']} for ${ran['cost_usd']:.2f}.")

    def flag(self, story, scenario, why):
        self.say(f"Flagged '{story['title']}': the steps of '{scenario.name}' pass before any code is written.")
        self.mainline.flag(story["id"], {"scenario": scenario.name, "why": why})


def short_id(story):
    return story["id"][:8].upper()
