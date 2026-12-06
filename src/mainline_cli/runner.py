"""Runs one story handed to a coding agent, scenario by scenario."""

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
            self.builder.work_on(story, scenario, feature)
        return story
