"""Mainline story 42538CFA, a tester whose test is broken is told why. The
failure is the suite's word on the tester's own test, so it holds nobody's
account of the code."""

import pytest
from dsl import SpecialistWorld


def test_the_tester_is_given_how_its_own_test_failed(tmp_path):
    world = SpecialistWorld(tmp_path)
    world.suite_said("checks/pay_check.txt:3: syntax error, unexpected end-of-input")

    world.run("tester")

    assert world.code == 0
    assert world.tester_was_told("checks/pay_check.txt:3: syntax error, unexpected end-of-input")
    assert world.tester_worked_on() == ["Pay by card"]
    assert not world.tester_was_told("linter")


def test_a_tester_on_its_first_run_is_told_of_no_failure(tmp_path):
    world = SpecialistWorld(tmp_path)

    world.run("tester")

    assert not world.tester_was_told("already written")


@pytest.mark.parametrize("capability", ["builder", "reviewer"])
def test_no_other_specialist_is_given_it(tmp_path, capability):
    world = SpecialistWorld(tmp_path)
    getattr(world, f"{capability}_job")()
    world.diff("+takes the money")
    world.suite_said("checks/pay_check.txt:3: syntax error")

    world.run(capability)

    assert world.code == 2
    assert world.said("tester")
    assert not world.reviewer_ran()
