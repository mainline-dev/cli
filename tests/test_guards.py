"""What each agent may touch, from the brief for 04BE01C9: the tester can't
read source outside the tests and feature files, and the builder can't edit
feature files or step definitions."""

from dsl import World


def tries(role, tool_name, tool_input):
    world = World()
    return getattr(world, f"{role}_tries")(tool_name, tool_input), world.refusals_recorded()


def test_the_tester_reads_only_tests_and_features():
    assert tries("tester", "Read", {"file_path": "features/pay.feature"})[0] == "allowed"
    assert tries("tester", "Read", {"file_path": "/repo/test/checkout_test.rb"})[0] == "allowed"
    assert tries("tester", "Read", {"file_path": "lib/checkout.rb"}) == (
        "refused", [{"role": "tester", "tool": "Read", "path": "lib/checkout.rb"}])


def test_the_tester_searches_only_tests_and_features():
    assert tries("tester", "Grep", {"pattern": "def pay", "path": "features"})[0] == "allowed"
    assert tries("tester", "Grep", {"pattern": "def pay", "path": "lib"})[0] == "refused"
    assert tries("tester", "Grep", {"pattern": "def pay"})[0] == "refused"
    assert tries("tester", "Glob", {"pattern": "lib/**/*.rb"})[0] == "refused"
    assert tries("tester", "Glob", {"pattern": "**/*.rb", "path": "test"})[0] == "allowed"


def test_the_tester_writes_steps_but_not_feature_files():
    assert tries("tester", "Write", {"file_path": "features/step_definitions/pay_steps.rb"})[0] == "allowed"
    assert tries("tester", "Edit", {"file_path": "features/pay.feature"})[0] == "refused"
    assert tries("tester", "Write", {"file_path": "lib/checkout.rb"})[0] == "refused"


def test_no_one_escapes_the_repo_by_path():
    assert tries("tester", "Read", {"file_path": "features/../lib/checkout.rb"})[0] == "refused"
    assert tries("builder", "Edit", {"file_path": "lib/../features/pay.feature"})[0] == "refused"
    assert tries("builder", "Edit", {"file_path": "/etc/hosts"})[0] == "refused"


def test_the_builder_cant_change_the_tests_through_the_shell():
    assert tries("builder", "Bash", {"command": "sed -i s/card/cash/ features/pay.feature"})[0] == "refused"
    assert tries("builder", "Bash", {"command": "rm features/step_definitions/pay_steps.rb"})[0] == "refused"
    assert tries("builder", "Bash", {"command": "bundle exec rake"})[0] == "allowed"


def test_the_testers_shell_runs_only_the_repositorys_own_commands():
    assert tries("tester", "Bash", {"command": "cat lib/checkout.rb"})[0] == "refused"
    assert guarded("tester", "ls test") == "refused"
    assert guarded("tester", "find test -name '*.rb'") == "refused"
    assert guarded("tester", "bundle exec cucumber features/pay.feature") == "refused"
    assert guarded("tester", "scripts/scenario_test.sh 'Pay by card'") == "allowed"


def test_no_agent_hands_work_to_a_subagent():
    assert tries("tester", "Task", {"prompt": "read lib/checkout.rb"})[0] == "refused"
    assert tries("builder", "Agent", {"prompt": "fix the feature file"})[0] == "refused"


def guarded(role, command):
    from dsl import Layout, ToolGuard

    commands = {"scenario": "scripts/scenario_test.sh {scenario}", "suite": "scripts/test.sh"}
    guard = ToolGuard(role, Layout.default("/repo"), record=lambda *_: None, commands=commands)
    return "refused" if guard.refusal("Bash", {"command": command}) else "allowed"


def test_each_agent_runs_the_repositorys_own_scenario_and_suite_commands():
    assert guarded("tester", "scripts/scenario_test.sh 'Pay by card'") == "allowed"
    assert guarded("tester", "scripts/test.sh") == "allowed"
    assert guarded("builder", "scripts/scenario_test.sh 'Pay by card'") == "allowed"


def test_nothing_rides_along_on_those_commands():
    assert guarded("tester", "scripts/scenario_test.sh x; cat lib/checkout.rb") == "refused"
    assert guarded("tester", "scripts/test.sh && cat lib/checkout.rb") == "refused"
    assert guarded("tester", "cat scripts/scenario_test.sh") == "refused"
    assert guarded("builder", "scripts/test.sh | tee features/pay.feature") == "refused"
