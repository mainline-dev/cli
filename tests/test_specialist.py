"""Mainline story CCEC1665, a tester agent writes a story's tests without
seeing the code. `mainline-specialist tester JOB` runs the tester on one job,
in the folder it is started in. That folder holds only what the job lets a
tester read: its container is given nothing else."""

from dsl import SpecialistWorld


def test_the_tester_works_on_the_jobs_scenario(tmp_path):
    world = SpecialistWorld(tmp_path)
    world.job(scenario="Pay by invoice")

    world.run("tester")

    assert world.code == 0
    assert world.tester_worked_on() == ["Pay by invoice"]
    assert world.tester_was_told("  When they pay by invoice\n  Then the order is paid")


def test_the_tester_edits_the_folder_it_is_started_in(tmp_path):
    world = SpecialistWorld(tmp_path)
    world.folder_with({"checks/pay_check.txt": "pays by card"})
    world.tester_will_try("Write", {"file_path": "checks/pay_by_card_check.txt", "content": "x"})

    world.run("tester")

    assert world.tester_worked_in_the_folder()
    assert world.tester_was() == ["allowed"]


def test_the_tester_writes_only_where_the_job_lets_it(tmp_path):
    world = SpecialistWorld(tmp_path)
    world.folder_with({"checks/pay_check.txt": "pays by card", "contracts/pay.txt": "the pay contract"})
    world.job(may_read=["checks", "contracts"], may_edit=["checks"])
    world.tester_will_try("Write", {"file_path": "contracts/pay.txt", "content": "x"})

    world.run("tester")

    assert world.tester_was() == ["refused"]


def test_the_jobs_plays_reach_the_tester(tmp_path):
    world = SpecialistWorld(tmp_path)
    world.job(plays=["Name each check for its scenario."])

    world.run("tester")

    assert world.tester_was_told("Name each check for its scenario.")


def test_a_job_for_another_capability_starts_no_run(tmp_path):
    world = SpecialistWorld(tmp_path)
    world.job(capability="builder")

    world.run("tester")

    assert world.code == 2
    assert world.said("builder")
    assert world.tester_worked_on() == []


def test_no_run_starts_without_an_api_key(tmp_path):
    world = SpecialistWorld(tmp_path)

    world.run("tester", env={})

    assert world.code == 2
    assert world.said("ANTHROPIC_API_KEY")
    assert world.tester_worked_on() == []


def test_the_tester_runs_nothing(tmp_path):
    world = SpecialistWorld(tmp_path)
    world.tester_will_try("Bash", {"command": "true"})

    world.run("tester")

    assert world.tester_was() == ["refused"]


def test_the_tester_reads_nothing_outside_its_folder(tmp_path):
    world = SpecialistWorld(tmp_path)
    world.folder_with({"checks/pay_check.txt": "pays by card"})
    world.beside_the_folder({"engine/pay.txt": "takes the money"})
    world.tester_will_try("Read", {"file_path": "../engine/pay.txt"})

    world.run("tester")

    assert world.tester_was() == ["refused"]


def test_the_tester_reads_and_writes_files_and_nothing_else(tmp_path):
    world = SpecialistWorld(tmp_path)
    world.tester_will_try("Monitor", {"command": "ls"})
    world.tester_will_try("WebFetch", {"url": "https://example.com"})
    world.tester_will_try("Skill", {"skill": "run"})
    world.tester_will_try("Glob", {"pattern": "**/*.txt"})

    world.run("tester")

    assert world.tester_was() == ["refused", "refused", "refused", "refused"]
    assert world.tester_was_given() == ["Edit", "Read", "Write"]


def test_the_tester_reads_its_folder_by_full_path(tmp_path):
    world = SpecialistWorld(tmp_path)
    world.folder_with({"checks/pay_check.txt": "pays by card"})
    world.tester_will_try("Read", {"file_path": "{folder}/checks/pay_check.txt"})

    world.run("tester")

    assert world.tester_was() == ["allowed"]


def test_the_tester_can_list_its_folder_without_a_shell(tmp_path):
    world = SpecialistWorld(tmp_path)
    world.folder_with({"checks/pay_check.txt": "pays by card"})
    world.tester_will_try("mcp__files__list_files", {})
    world.tester_will_try("mcp__files__search_files", {"pattern": "card"})

    world.run("tester")

    assert world.tester_could_list() == ["checks/pay_check.txt"]
    assert world.tester_was() == ["allowed", "allowed"]


def test_a_run_answers_with_its_outcome_model_and_cost(tmp_path):
    world = SpecialistWorld(tmp_path)
    world.claude_serves("claude-fable-5-2", cost_usd=0.37)

    world.run("tester")

    answer = world.answer()
    assert answer["capability"] == "tester"
    assert answer["outcome"] == "finished"
    assert answer["model"] == "claude-fable-5-2"
    assert answer["cost_usd"] == 0.37
    assert answer["sdk"]


def test_a_run_shows_each_thing_the_tester_does(tmp_path):
    world = SpecialistWorld(tmp_path)
    world.folder_with({"checks/pay_check.txt": "pays by card"})
    world.tester_will_try("Read", {"file_path": "checks/pay_check.txt"})
    world.tester_will_try("Bash", {"command": "ls"})

    world.run("tester")

    assert world.showed("Read", "checks/pay_check.txt")
    assert world.showed("Bash", "refused")


def test_the_testers_closing_words_are_in_the_answer(tmp_path):
    world = SpecialistWorld(tmp_path)
    world.claude_closes_with("This scenario can't be tested from what is here.")

    world.run("tester")

    assert world.answer()["said"] == "This scenario can't be tested from what is here."


def test_the_tester_answers_in_words_not_in_a_form(tmp_path):
    world = SpecialistWorld(tmp_path)

    world.run("tester")

    assert world.tester_was_asked_for_words()
