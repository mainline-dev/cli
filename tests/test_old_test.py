"""Mainline story 2EAE6154, new work breaks an old acceptance test. When the
person says the old test is out of date, the tester's job names it, and the
tester brings that one test in line with the new scenario. It still sees none
of the code."""

import pytest
from dsl import SpecialistWorld

OLD_TEST = {"file": "checks/pay_check.txt", "name": "pays by cash alone"}


@pytest.fixture
def world(tmp_path):
    world = SpecialistWorld(tmp_path)
    world.folder_with({"checks/pay_check.txt": "pays by cash alone", "checks/till_check.txt": "opens the till"})
    world.job(
        scenario="Pay by card",
        may_read=["checks", "checks/pay_check.txt"],
        may_edit=["checks/pay_check.txt"],
        old_test=OLD_TEST,
    )
    return world


def test_the_tester_is_given_the_old_test_and_the_new_scenario(world):
    world.run("tester")

    assert world.code == 0
    assert world.tester_was_told("pays by cash alone")
    assert world.tester_was_told("checks/pay_check.txt")
    assert world.tester_was_told("  When they pay by card\n  Then the order is paid")


def test_the_tester_is_not_asked_for_a_new_test(world):
    world.run("tester")

    assert world.tester_was_instructed("Change that test and nothing else")
    assert not world.tester_was_instructed("Write one test for this scenario")


def test_the_tester_changes_that_file_and_no_other(world):
    world.tester_will_try("Write", {"file_path": "checks/till_check.txt", "content": "x"})
    world.tester_will_try("Write", {"file_path": "checks/pay_check.txt", "content": "pays by cash or card"})

    world.run("tester")

    assert world.tester_was() == ["refused", "allowed"]
    assert world.holds("checks/pay_check.txt") == "pays by cash or card"


def test_the_answer_names_the_old_test(world):
    world.run("tester")

    assert world.answer()["old_test"] == OLD_TEST


def test_a_run_on_a_new_test_names_no_old_one(tmp_path):
    world = SpecialistWorld(tmp_path)

    world.run("tester")

    assert "old_test" not in world.answer()
    assert world.tester_was_instructed("Write one test for this scenario")


@pytest.mark.parametrize("named", ["pays by cash alone", {"file": "checks/pay_check.txt"}, {"file": "", "name": "x"}])
def test_a_job_that_names_its_old_test_badly_starts_no_run(world, named):
    world.job(old_test=named)

    world.run("tester")

    assert world.code == 2
    assert world.said("old test")
    assert world.tester_worked_on() == []
