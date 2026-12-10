"""Mainline story E69F117C, the plugin works a story through its specialists.
The tester takes no note, because whoever writes one has seen the code. What
the linter said about the tester's own file holds none, so it may have that."""

import pytest
from dsl import SpecialistWorld


def test_the_tester_is_given_what_the_linter_said_about_its_test(tmp_path):
    world = SpecialistWorld(tmp_path)
    world.linter_said("checks/pay_check.txt:3: line too long")

    world.run("tester")

    assert world.code == 0
    assert world.tester_was_told("checks/pay_check.txt:3: line too long")
    assert world.tester_worked_on() == ["Pay by card"]


def test_a_tester_with_nothing_to_put_right_is_told_of_no_linter(tmp_path):
    world = SpecialistWorld(tmp_path)

    world.run("tester")

    assert not world.tester_was_told("linter")


@pytest.mark.parametrize("capability", ["builder", "reviewer"])
def test_no_other_specialist_is_given_it(tmp_path, capability):
    world = SpecialistWorld(tmp_path)
    getattr(world, f"{capability}_job")()
    world.diff("+takes the money")
    world.linter_said("engine/pay.txt:1: line too long")

    world.run(capability)

    assert world.code == 2
    assert world.said("tester")
    assert not world.reviewer_ran()
