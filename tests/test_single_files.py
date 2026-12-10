"""Mainline story E69F117C, the plugin works a story through its specialists.
A builder's job can name a single file, such as the one that loads the rest.
Claude's own edit tool puts a new file beside the one it changes, and the
folder around a single file is read-only, so the specialist has a tool of its
own that changes the file where it is."""

import pytest
from dsl import FilesWorld, SpecialistWorld


@pytest.fixture
def world(tmp_path):
    world = FilesWorld(tmp_path)
    world.folder_with({"shop.txt": "load till\nload bell\n", "notes.txt": "load till\n"})
    world.may_change("shop.txt")
    yield world
    world.unlock_the_folder()


def test_a_single_file_is_changed_in_a_folder_that_is_locked(world):
    world.lock_the_folder()

    world.edit("shop.txt", "load bell", "load bell\nload cards")

    assert not world.refused
    assert world.holds("shop.txt") == "load till\nload bell\nload cards\n"


@pytest.mark.parametrize("path", ["notes.txt", "../shop.txt", "", "missing.txt"])
def test_no_other_file_is_changed(world, path):
    world.beside_it({"shop.txt": "load till\n"})

    world.edit(path, "load till", "load nothing")

    assert world.refused
    assert world.holds("notes.txt") == "load till\n"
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


def test_a_job_with_no_single_file_has_no_such_tool(world):
    world.may_change()

    assert world.tools() == ["list_files", "search_files"]


def a_builder(tmp_path, may_edit):
    world = SpecialistWorld(tmp_path)
    world.folder_with({"checks/pay_check.txt": "pays by card", "engine/pay.txt": "takes the money",
                       "shop.txt": "load till", "notes.txt": "about the shop"})
    world.builder_job(may_edit=may_edit)
    return world


EDIT = "mcp__files__edit_file"


def test_the_builder_uses_it_on_the_file_its_job_names_and_no_other(tmp_path):
    world = a_builder(tmp_path, may_edit=["engine", "shop.txt"])
    for path in ("shop.txt", "notes.txt", "checks/pay_check.txt", "../shop.txt"):
        world.builder_will_try(EDIT, {"path": path, "old_text": "a", "new_text": "b"})

    world.run("builder")

    assert world.builder_was() == ["allowed", "refused", "refused", "refused"]


def test_the_builder_is_sent_to_it_when_its_usual_tool_would_fail(tmp_path):
    world = a_builder(tmp_path, may_edit=["engine", "shop.txt"])
    world.builder_will_try("Edit", {"file_path": "shop.txt"})
    world.builder_will_try("Write", {"file_path": "shop.txt", "content": "x"})
    world.builder_will_try("Edit", {"file_path": "engine/pay.txt"})

    world.run("builder")

    assert world.builder_was() == ["refused", "refused", "allowed"]
    assert all("edit_file" in why for why in world.builder_was_told_why())


def test_a_builder_whose_job_names_only_folders_does_not_have_it(tmp_path):
    world = a_builder(tmp_path, may_edit=["engine"])
    world.builder_will_try(EDIT, {"path": "engine/pay.txt", "old_text": "a", "new_text": "b"})

    world.run("builder")

    assert world.builder_was() == ["refused"]


def test_a_refactorer_that_only_suggests_does_not_have_it(tmp_path):
    world = a_builder(tmp_path, may_edit=["engine"])
    world.refactorer_job(may_edit=["engine", "shop.txt"])
    world.diff("+takes the money")
    world.refactorer_will_try(EDIT, {"path": "shop.txt", "old_text": "a", "new_text": "b"})

    world.run("refactorer")

    assert world.refactorer_was() == ["refused"]
