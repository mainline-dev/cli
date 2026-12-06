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
        story = self.repo.story_in_progress()
        if story:
            self.say(f"Picking up '{story['title']}' where it stopped.")
        else:
            story = self.mainline.claim(self.repo.remote)
            if story is None:
                return None
            self.repo.remember_story(story)
            self.say(f"Claimed '{story['title']}'.")
        feature = self.mainline.feature_file(story["id"])
        self.repo.place_feature(story, feature)
        finished = True
        for scenario in scenarios_in(feature):
            if self.mainline.scenario_landed(story, scenario.name):
                self.say(f"'{scenario.name}' already landed.")
                continue
            if not self.land(story, scenario, feature):
                message = f"mainline: {short_id(story)} / {scenario.name}"
                self.repo.put_away(message)
                self.say(f"The run's changes are stashed as '{message}'.")
                finished = False
                break
        if finished:
            self.repo.forget_story()
        self.say(f"This run cost ${self.cost_usd:.2f}.")
        return story

    def status(self):
        """Each scenario of the story in progress: landed, stashed or not
        started."""
        story = self.repo.story_in_progress()
        if not story:
            self.say("No story is in progress in this clone.")
            return []
        states = []
        for scenario in scenarios_in(self.mainline.feature_file(story["id"])):
            if self.mainline.scenario_landed(story, scenario.name):
                states.append(("landed", scenario.name))
            elif self.mainline.scenario_stashed(story, scenario.name):
                states.append(("stashed", scenario.name))
            else:
                states.append(("not started", scenario.name))
        return states

    def land(self, story, scenario, feature):
        problem = self.repo.tests_setup_problem()
        if problem:
            self.say(f"Stopped before the tester: {problem}")
            return False
        reasons = self.work(self.tester, "tester", story, scenario, feature,
                            brief=self.repo.tester_brief()).get("changed_tests", [])
        if self.changes_existing_tests(story, scenario) or self.weakens_tests(story, scenario):
            return False
        if self.repo.scenario_passes(scenario):
            self.flag(story, scenario, "steps-pass-before-code",
                      f"the steps of '{scenario.name}' pass before any code is written")
            return False
        self.work(self.builder, "builder", story, scenario, feature)
        if not self.repo.scenario_passes(scenario):
            self.say(f"Stopped: '{scenario.name}' still fails, so nothing was committed.")
            return False
        if not self.repo.suite_passes():
            self.say(f"Stopped: '{scenario.name}' passes but the full suite fails, so nothing was committed.")
            return False
        if self.changes_existing_tests(story, scenario) or self.weakens_tests(story, scenario):
            return False
        changed_tests, advice = self.changed_tests(reasons), self.repo.advice()
        sha = self.repo.commit_to_trunk(f"[{short_id(story)}] {scenario.name}")
        self.mainline.record(story["id"], "committed", {"scenario": scenario.name, "sha": sha})
        self.say(f"Committed '{scenario.name}' to trunk as {sha}.")
        entry = {"scenario": scenario.name, "sha": sha, "changed_tests": changed_tests, "advice": advice}
        self.repo.note_walkthrough(story, entry)
        self.mainline.record(story["id"], "walkthrough", entry)
        return True

    def changed_tests(self, reasons):
        """Every existing test that gained lines, from the diff so none is
        missed, each with the tester's reason for it."""
        why = {(reason["file"], reason["test"]): reason["reason"] for reason in reasons}
        return [{"file": change["file"], "test": test, "reason": why.get((change["file"], test), "no reason given")}
                for change in self.repo.existing_tests_extended() for test in change["tests"]]

    def work(self, agent, role, story, scenario, feature, **brief):
        ran = agent.work_on(story, scenario, feature, **brief)
        self.cost_usd += ran["cost_usd"]
        self.mainline.record(
            story["id"], "agent_run",
            {"role": role, "scenario": scenario.name, "model": ran["model"], "cost_usd": ran["cost_usd"]},
        )
        self.say(f"The {role} worked on '{scenario.name}' with {ran['model']} for ${ran['cost_usd']:.2f}.")
        return ran

    def changes_existing_tests(self, story, scenario):
        """Whether an existing test lost or changed a line, which means the
        story changes what an existing scenario promises. People decide that,
        in Mainline, so the run stops."""
        changed = self.repo.existing_tests_changed()
        if not changed:
            return False
        names = ", ".join(f"'{test}' ({change['file']})" for change in changed for test in change["tests"])
        self.flag(story, scenario, "changes-existing-scenarios",
                  f"'{scenario.name}' changes what existing tests promise: {names}. Edit the scenarios in Mainline",
                  affected=changed)
        return True

    def weakens_tests(self, story, scenario):
        """Whether a line added to the tests switches one off or asserts
        nothing, which no scenario needs."""
        found = self.repo.weakened_tests()
        if not found:
            return False
        lines = "; ".join(f"{item['file']}: {item['line']} ({item['why']})" for item in found)
        self.flag(story, scenario, "weakened-test", f"a test was switched off or asserts nothing: {lines}",
                  lines=found)
        return True

    def flag(self, story, scenario, why, words, **details):
        self.say(f"Flagged '{story['title']}': {words}.")
        self.mainline.flag(story["id"], {"scenario": scenario.name, "why": why, **details})


def short_id(story):
    return story["id"][:8].upper()
