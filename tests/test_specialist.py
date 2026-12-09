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
