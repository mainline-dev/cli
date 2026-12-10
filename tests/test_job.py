"""Mainline story CCEC1665, a tester agent writes a story's tests without
seeing the code. A job says what one specialist run may read and change.
The launcher mounts only those paths into the specialist's container, and
checks afterwards that nothing else changed."""

from dsl import JobWorld


def test_the_container_gets_only_the_paths_the_job_lets_it_read(tmp_path):
    world = JobWorld(tmp_path)
    world.checkout_with(["checks/pay_check.txt", "engine/pay.txt"])
    world.job(may_read=["checks"], may_edit=["checks"])

    world.ask_for_mounts()

    assert world.code == 0
    assert world.mounted() == {"checks": "write"}


def test_a_path_it_may_read_and_not_change_is_read_only(tmp_path):
    world = JobWorld(tmp_path)
    world.checkout_with(["checks/pay_check.txt", "contracts/pay.txt"])
    world.job(may_read=["checks", "contracts"], may_edit=["checks"])

    world.ask_for_mounts()

    assert world.mounted() == {"checks": "write", "contracts": "read"}


def test_a_folder_held_back_is_masked(tmp_path):
    world = JobWorld(tmp_path)
    world.checkout_with(["checks/pay_check.txt", "checks/wiring/till.txt"])
    world.job(may_read=["checks"], may_not_read=["checks/wiring"])

    world.ask_for_mounts()

    assert world.masked() == ["checks/wiring"]


def test_a_path_the_checkout_lacks_is_passed_over(tmp_path):
    world = JobWorld(tmp_path)
    world.checkout_with(["checks/pay_check.txt"])
    world.job(may_read=["checks", "contracts"], may_not_read=["checks/wiring"])

    world.ask_for_mounts()

    assert world.mounted() == {"checks": "write"}
    assert world.masked() == []


def test_a_file_cannot_be_held_back(tmp_path):
    world = JobWorld(tmp_path)
    world.checkout_with(["checks/pay_check.txt", "checks/till_wiring.txt"])
    world.job(may_read=["checks"], may_not_read=["checks/till_wiring.txt"])

    world.ask_for_mounts()

    assert world.code == 2
    assert world.said("checks/till_wiring.txt")
    assert world.mounted() == {}


def test_a_job_with_a_part_missing_mounts_nothing(tmp_path):
    world = JobWorld(tmp_path)
    world.checkout_with(["checks/pay_check.txt"])
    world.job(without=["scenario"])

    world.ask_for_mounts()

    assert world.code == 2
    assert world.said("scenario")
    assert world.mounted() == {}


def test_a_change_outside_the_paths_it_may_edit_fails_the_run(tmp_path):
    world = JobWorld(tmp_path)
    world.job(may_edit=["checks"])

    world.check_changes(["checks/pay_by_card_check.txt", "engine/pay.txt"])

    assert world.code == 1
    assert world.said("engine/pay.txt")
    assert not world.said("checks/pay_by_card_check.txt")


def test_changes_inside_the_paths_it_may_edit_pass(tmp_path):
    world = JobWorld(tmp_path)
    world.job(may_edit=["checks"])

    world.check_changes(["checks/pay_by_card_check.txt", "checks/steps/pay.txt"])

    assert world.code == 0


def test_a_path_that_only_starts_like_an_editable_one_is_outside(tmp_path):
    world = JobWorld(tmp_path)
    world.job(may_edit=["checks"])

    world.check_changes(["checks_old/pay.txt"])

    assert world.code == 1
    assert world.said("checks_old/pay.txt")


def test_the_launcher_is_told_which_image_to_run(tmp_path):
    world = JobWorld(tmp_path)
    world.checkout_with(["checks/pay_check.txt"])
    world.job(image="mainline/specialist:0.3.1")

    world.ask_for_mounts()

    assert world.image() == "mainline/specialist:0.3.1"


def test_the_launcher_is_told_which_capability_to_run(tmp_path):
    world = JobWorld(tmp_path)
    world.checkout_with(["checks/pay_check.txt"])
    world.job()

    world.ask_for_mounts()

    assert world.capability() == "tester"


def test_a_checkout_with_none_of_the_jobs_paths_starts_nothing(tmp_path):
    world = JobWorld(tmp_path)
    world.checkout_with([])
    world.job(may_read=["checks", "contracts"])

    world.ask_for_mounts()

    assert world.code == 2
    assert world.said("checks")
    assert world.mounted() == {}
