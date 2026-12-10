"""Mainline story 23402420. The builder may be given a note beside its job,
such as the failing test's output. No other specialist is: whoever writes a
note has seen the code, and a note to the tester would leak it."""

from dsl import SpecialistWorld


def test_the_builder_is_told_its_note(tmp_path):
    world = SpecialistWorld(tmp_path)
    world.builder_job()
    world.note("The till stays shut: expected open, got shut.")

    world.run("builder")

    assert world.code == 0
    assert world.builder_was_told("The till stays shut: expected open, got shut.")


def test_the_tester_is_refused_a_note(tmp_path):
    world = SpecialistWorld(tmp_path)
    world.note("The till is opened by engine/pay.txt.")

    world.run("tester")

    assert world.code == 2
    assert world.said("note")
    assert world.tester_worked_on() == []


def test_a_note_that_cannot_be_read_starts_no_run(tmp_path):
    world = SpecialistWorld(tmp_path)
    world.builder_job()
    world.note_is_missing()

    world.run("builder")

    assert world.code == 2
    assert world.said("note")
    assert world.builder_worked_on() == []
