"""Mainline story CCEC1665, a tester agent writes a story's tests without
seeing the code. `mainline-specialist tester STORY` runs the tester in a
folder of its own, which holds the story's scenarios from Mainline and the
paths the repository lets a tester read, and nothing else."""

from dsl import SpecialistWorld


def test_tester_sees_scenarios_not_code(tmp_path):
    world = SpecialistWorld(tmp_path)
    world.repo_with({"checks/pay_check.txt": "pays by card", "engine/pay.txt": "takes the money"},
                    tester_may_read=["checks"])

    world.run("tester")

    assert world.tester_had_scenario("Pay by card")
    assert world.tester_had() == ["checks/pay_check.txt"]
    assert world.tester_worked_outside_the_repo()


def test_the_tester_gets_only_what_is_committed(tmp_path):
    world = SpecialistWorld(tmp_path)
    world.repo_with({"checks/pay_check.txt": "pays by card"}, tester_may_read=["checks"])
    world.left_uncommitted({"checks/pay_check.txt": "pays by cheque", "checks/notes.txt": "the engine rounds down"})

    world.run("tester")

    assert world.tester_had() == ["checks/pay_check.txt"]
    assert world.tester_read("checks/pay_check.txt") == "pays by card"


def test_a_path_the_repository_lacks_is_passed_over(tmp_path):
    world = SpecialistWorld(tmp_path)
    world.repo_with({"checks/pay_check.txt": "pays by card"}, tester_may_read=["checks", "contracts"])

    world.run("tester")

    assert world.tester_had() == ["checks/pay_check.txt"]


def test_a_run_covers_the_one_scenario_it_is_given(tmp_path):
    world = SpecialistWorld(tmp_path)
    world.repo_with({"checks/pay_check.txt": "pays by card"}, tester_may_read=["checks"])
    world.story_has(["Pay by card", "Pay by invoice"])

    world.run("tester", scenario="Pay by invoice")

    assert world.tester_worked_on() == ["Pay by invoice"]


def test_a_scenario_the_story_lacks_starts_no_run(tmp_path):
    world = SpecialistWorld(tmp_path)
    world.repo_with({"checks/pay_check.txt": "pays by card"}, tester_may_read=["checks"])

    world.run("tester", scenario="Pay by cheque")

    assert world.code == 2
    assert world.said("Pay by cheque")
    assert world.tester_worked_on() == []


def test_no_run_starts_without_an_api_key(tmp_path):
    world = SpecialistWorld(tmp_path)
    world.repo_with({"checks/pay_check.txt": "pays by card"}, tester_may_read=["checks"])

    world.run("tester", env={})

    assert world.code == 2
    assert world.said("ANTHROPIC_API_KEY")
    assert world.tester_worked_on() == []


def test_a_folder_inside_a_readable_one_can_be_held_back(tmp_path):
    world = SpecialistWorld(tmp_path)
    world.repo_with({"checks/pay_check.txt": "pays by card", "checks/wiring/till.txt": "talks to the engine"},
                    tester_may_read=["checks"], tester_may_not_read=["checks/wiring"])

    world.run("tester")

    assert world.tester_had() == ["checks/pay_check.txt"]


def test_the_tester_runs_nothing(tmp_path):
    world = SpecialistWorld(tmp_path)
    world.repo_with({"checks/pay_check.txt": "pays by card"}, tester_may_read=["checks"])
    world.tester_will_try("Bash", {"command": "true"})

    world.run("tester")

    assert world.tester_was() == ["refused"]


def test_the_tester_may_search_the_whole_of_its_folder(tmp_path):
    world = SpecialistWorld(tmp_path)
    world.repo_with({"checks/pay_check.txt": "pays by card"}, tester_may_read=["checks"])
    world.tester_will_try("Glob", {"pattern": "**/*.txt"})
    world.tester_will_try("Read", {"file_path": "../engine/pay.txt"})

    world.run("tester")

    assert world.tester_was() == ["allowed", "refused"]


def test_a_run_says_the_model_that_served_it_and_what_it_cost(tmp_path):
    world = SpecialistWorld(tmp_path)
    world.repo_with({"checks/pay_check.txt": "pays by card"}, tester_may_read=["checks"])
    world.claude_serves("claude-fable-5-2", cost_usd=0.37)

    world.run("tester")

    assert world.said("claude-fable-5-2")
    assert world.said("$0.37")


def test_the_tester_reads_its_folder_by_full_path(tmp_path):
    world = SpecialistWorld(tmp_path)
    world.repo_with({"checks/pay_check.txt": "pays by card"}, tester_may_read=["checks"])
    world.tester_will_try("Read", {"file_path": "{folder}/checks/pay_check.txt"})

    world.run("tester")

    assert world.tester_was() == ["allowed"]


def test_the_tester_can_list_its_folder_without_a_shell(tmp_path):
    world = SpecialistWorld(tmp_path)
    world.repo_with({"checks/pay_check.txt": "pays by card", "engine/pay.txt": "takes the money"},
                    tester_may_read=["checks"])
    world.tester_will_try("mcp__files__list_files", {})
    world.tester_will_try("mcp__files__search_files", {"pattern": "card"})

    world.run("tester")

    assert world.tester_could_list() == ["checks/pay_check.txt"]
    assert world.tester_was() == ["allowed", "allowed"]
