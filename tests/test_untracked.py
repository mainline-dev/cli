"""What git doesn't track stays on the developer's machine. A checkout holds
more than the repository does, such as a .env, and whatever a specialist reads
goes to the model. So the launcher lists what git doesn't track, and the
specialist's container gets something empty in its place."""

import pytest
from dsl import JobWorld


def a_checkout(tmp_path, *more):
    world = JobWorld(tmp_path)
    world.checkout_with([".git/HEAD", "checks/pay_check.txt", "checks/wiring/till.txt", "engine/pay.txt", *more])
    return world


def test_a_file_git_does_not_track_is_blanked(tmp_path):
    world = a_checkout(tmp_path, ".env")
    world.git_does_not_track([".env"])
    world.reviewer_job()

    world.ask_for_mounts()

    assert world.code == 0
    assert world.blanked() == [".env"]


def test_a_folder_git_tracks_nothing_in_is_masked(tmp_path):
    world = a_checkout(tmp_path, "tmp/dump.txt")
    world.git_does_not_track(["tmp/"])
    world.reviewer_job()

    world.ask_for_mounts()

    assert world.masked() == [".git", "tmp"]
    assert world.blanked() == []


def test_it_is_hidden_in_a_folder_the_specialist_may_change_too(tmp_path):
    world = a_checkout(tmp_path, "engine/till.key")
    world.git_does_not_track(["engine/till.key"])
    world.builder_job()

    world.ask_for_mounts()

    assert world.mounted()["engine"] == "write"
    assert world.blanked() == ["engine/till.key"]


def test_what_the_container_never_gets_needs_no_hiding(tmp_path):
    world = a_checkout(tmp_path, ".env", "checks/wiring/till.key")
    world.git_does_not_track([".env", "checks/wiring/till.key"])
    world.job(may_read=["checks"], may_not_read=["checks/wiring"])

    world.ask_for_mounts()

    assert world.masked() == ["checks/wiring"]
    assert world.blanked() == []


def test_it_is_hidden_in_a_folder_shown_inside_one_held_back(tmp_path):
    world = a_checkout(tmp_path, "checks/wiring/till.key")
    world.git_does_not_track(["checks/wiring/till.key"])
    world.reviewer_job(may_read=[".", "checks/wiring"], may_not_read=["checks"])

    world.ask_for_mounts()

    assert world.blanked() == ["checks/wiring/till.key"]


def test_a_folder_held_back_inside_a_hidden_one_is_hidden_once(tmp_path):
    world = a_checkout(tmp_path, "tmp/wiring/till.txt")
    world.git_does_not_track(["tmp/"])
    world.reviewer_job(may_not_read=[".git", "tmp/wiring"])

    world.ask_for_mounts()

    assert world.masked() == [".git", "tmp"]


def test_a_link_is_left_as_it_is(tmp_path):
    world = a_checkout(tmp_path, ".env")
    world.link("env", to=".env")
    world.git_does_not_track([".env", "env"])
    world.reviewer_job()

    world.ask_for_mounts()

    assert world.blanked() == [".env"]


@pytest.mark.parametrize("name", ["keys, old.txt", 'the "real" key.txt', "a:b.txt"])
def test_a_name_docker_could_misread_is_still_hidden(tmp_path, name):
    world = a_checkout(tmp_path, name)
    world.git_does_not_track([name])
    world.reviewer_job()

    world.ask_for_mounts()

    assert world.blanked() == [name]


@pytest.mark.parametrize("name", ["two\nlines.txt", "lines.txt\n"])
def test_a_name_that_runs_over_a_line_starts_nothing(tmp_path, name):
    world = a_checkout(tmp_path, name)
    world.git_does_not_track([name])
    world.reviewer_job()

    world.ask_for_mounts()

    assert world.code == 2
    assert world.said("lines.txt")
    assert world.mounted() == {}


@pytest.mark.parametrize("untracked", ["engine/", "checks/wiring/"])
def test_a_job_on_a_folder_git_tracks_nothing_in_starts_nothing(tmp_path, untracked):
    world = a_checkout(tmp_path)
    world.git_does_not_track([untracked])
    world.builder_job()

    world.ask_for_mounts()

    assert world.code == 2
    assert world.said(untracked.rstrip("/"))
    assert world.mounted() == {}


def test_a_launcher_too_old_to_say_what_git_tracks_starts_nothing(tmp_path):
    world = a_checkout(tmp_path)
    world.reviewer_job()

    world.ask_for_mounts_as_an_older_launcher()

    assert world.code == 2
    assert world.said("Update the launcher")
    assert world.mounted() == {}
