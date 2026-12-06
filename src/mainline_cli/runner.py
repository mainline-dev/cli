"""Runs one story handed to a coding agent, scenario by scenario. The tester
writes a scenario's steps, which must fail before the builder writes any
code: steps that already pass test nothing, so the runner flags the story
and stops."""

from mainline_cli.scenarios import scenarios_in


class Runner:
    def __init__(self, mainline, tester, builder, repo, say):
        self.mainline = mainline
        self.tester = tester
        self.builder = builder
        self.repo = repo
        self.say = say

    def run(self):
        story = self.mainline.claim(self.repo.remote)
        if story is None:
            return None
        feature = self.mainline.feature_file(story["id"])
        for scenario in scenarios_in(feature):
            self.tester.work_on(story, scenario, feature)
            if self.repo.scenario_passes(scenario):
                self.flag(story, scenario, "steps-pass-before-code")
                return story
            self.builder.work_on(story, scenario, feature)
        return story

    def flag(self, story, scenario, why):
        self.say(f"Flagged '{story['title']}': the steps of '{scenario.name}' pass before any code is written.")
        self.mainline.flag(story["id"], {"scenario": scenario.name, "why": why})
