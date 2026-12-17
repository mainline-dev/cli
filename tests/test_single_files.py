"""Mainline story E69F117C, the plugin works a story through its specialists.
A builder's job can name a single file, such as the one that loads the rest.
The folder around a single file is read-only, so a file is always changed
where it is, with nothing put beside it."""

import pytest
from dsl import FilesWorld, SpecialistWorld


@pytest.fixture
def world(tmp_path):
    world = FilesWorld(tmp_path)
    world.folder_with({"shop.txt": "load till\nload bell\n", "notes.txt": "load till\n"})
    yield world
    world.unlock_the_folder()


def test_a_single_file_is_changed_in_a_folder_that_is_locked(world):
    world.lock_the_folder()

    world.edit("shop.txt", "load bell", "load bell\nload cards")

    assert not world.refused
    assert world.holds("shop.txt") == "load till\nload bell\nload cards\n"


def test_a_single_file_is_replaced_in_a_folder_that_is_locked(world):
    world.lock_the_folder()

    world.write("shop.txt", "load cards\n")

    assert not world.refused
    assert world.holds("shop.txt") == "load cards\n"


@pytest.mark.parametrize("path", ["../shop.txt", "", "missing.txt"])
def test_nothing_outside_the_folder_is_changed(world, path):
    world.beside_it({"shop.txt": "load till\n"})

    world.edit(path, "load till", "load nothing")

    assert world.refused
    assert world.holds("../shop.txt") == "load till\n"


@pytest.mark.parametrize("old", ["load cards", "load", ""])
def test_text_that_is_not_there_exactly_once_changes_nothing(world, old):
    world.edit("shop.txt", old, "x")

    assert world.refused
    assert world.holds("shop.txt") == "load till\nload bell\n"


def test_line_endings_stay_as_they_were(world):
    world.folder_with({"shop.txt": ""})
    (world.work / "shop.txt").write_bytes(b"load till\r\nload bell\r\n")

    world.edit("shop.txt", "load bell", "load cards")

    assert world.holds("shop.txt") == "load till\r\nload cards\r\n"


def a_builder(tmp_path, may_edit):
    world = SpecialistWorld(tmp_path)
    world.folder_with(
        {
            "checks/pay_check.txt": "pays by card",
            "engine/pay.txt": "takes the money",
            "shop.txt": "load till",
            "notes.txt": "about the shop",
        }
    )
    world.builder_job(may_edit=may_edit)
    return world


def edit(path):
    return "Edit", {"file_path": path, "old_string": "load till", "new_string": "load cards"}


def test_the_builder_changes_the_file_its_job_names_and_no_other(tmp_path):
    world = a_builder(tmp_path, may_edit=["engine", "shop.txt"])
    for path in ("shop.txt", "notes.txt", "checks/pay_check.txt", "../shop.txt"):
        world.builder_will_try(*edit(path))

    world.run("builder")

    assert world.builder_was() == ["allowed", "refused", "refused", "refused"]
    assert world.holds("shop.txt") == "load cards"


def test_a_refactorer_that_only_suggests_changes_nothing(tmp_path):
    world = a_builder(tmp_path, may_edit=["engine"])
    world.refactorer_job(may_edit=["engine", "shop.txt"])
    world.diff("+takes the money")
    world.refactorer_will_try(*edit("shop.txt"))

    world.run("refactorer")

    assert world.refactorer_was() == ["refused"]
    assert world.holds("shop.txt") == "load till"
