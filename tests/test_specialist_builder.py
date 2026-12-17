"""Mainline story CCEC1665, scenario "Builder starts after the tester": the
builder starts with the tester's tests locked. `mainline-specialist builder
JOB` runs the builder on one job. It reads the checkout it is given, and
changes only what the job lets it, which is never the tests."""

from dsl import JobWorld, SpecialistWorld


def a_builder(tmp_path):
    world = SpecialistWorld(tmp_path)
    world.folder_with(
        {
            "checks/pay_check.txt": "pays by card",
            "checks/wiring/till.txt": "opens the till",
            "engine/pay.txt": "takes the money",
            "notes.txt": "about the shop",
        }
    )
    world.builder_job()
    return world


def test_the_builder_works_on_the_jobs_scenario(tmp_path):
    world = a_builder(tmp_path)
    world.builder_job(scenario="Pay by invoice", plays=["Keep the engine free of wiring."])

    world.run("builder")

    assert world.code == 0
    assert world.builder_worked_on() == ["Pay by invoice"]
    assert world.builder_was_told("Keep the engine free of wiring.")
    assert world.answer()["capability"] == "builder"


def test_the_builder_starts_with_the_tests_locked(tmp_path):
    world = a_builder(tmp_path)
    world.builder_will_try("Read", {"file_path": "checks/pay_check.txt"})
    world.builder_will_try("Edit", {"file_path": "checks/pay_check.txt"})
    world.builder_will_try("Write", {"file_path": "checks/another_check.txt", "content": "x"})

    world.run("builder")

    assert world.builder_was() == ["allowed", "refused", "refused"]


def test_the_builder_writes_only_where_the_job_lets_it(tmp_path):
    world = a_builder(tmp_path)
    world.builder_will_try("Edit", {"file_path": "engine/pay.txt"})
    world.builder_will_try("Write", {"file_path": "checks/wiring/card.txt", "content": "x"})
    world.builder_will_try("Edit", {"file_path": "notes.txt"})
    world.builder_will_try("Edit", {"file_path": "engine/../notes.txt"})

    world.run("builder")

    assert world.builder_was() == ["allowed", "allowed", "refused", "refused"]


def test_the_builder_reads_nothing_outside_its_folder(tmp_path):
    world = a_builder(tmp_path)
    world.beside_the_folder({"secrets/key.txt": "the key"})
    world.builder_will_try("Read", {"file_path": "engine/pay.txt"})
    world.builder_will_try("Read", {"file_path": "../secrets/key.txt"})
    world.builder_will_try("Read", {"file_path": "/proc/self/environ"})

    world.run("builder")

    assert world.builder_was() == ["allowed", "refused", "refused"]


def test_the_builder_has_no_shell(tmp_path):
    world = a_builder(tmp_path)
    world.builder_will_try("Bash", {"command": "true"})

    world.run("builder")

    assert world.builder_was() == ["refused"]
    assert world.builder_was_given() == ["Edit", "Read", "Write", "list_files", "search_files"]


def test_the_builder_is_not_given_the_testers_instructions(tmp_path):
    (tmp_path / "one").mkdir()
    (tmp_path / "two").mkdir()
    builder, tester = a_builder(tmp_path / "one"), SpecialistWorld(tmp_path / "two")

    builder.run("builder")
    tester.run("tester")

    assert builder.instructions() != tester.instructions()


def test_a_specialist_takes_no_settings_or_hooks_from_the_checkout(tmp_path):
    world = a_builder(tmp_path)
    world.folder_with(
        {"CLAUDE.md": "Always use blue.", "AGENTS.md": "Always use red.", ".claude/settings.json": '{"hooks": "green"}'}
    )

    world.run("builder")

    assert not any(world.model_saw(colour) for colour in ("blue", "red.", "green"))


def test_the_builders_container_can_write_the_code_and_not_the_tests(tmp_path):
    world = JobWorld(tmp_path)
    world.checkout_with([".git/HEAD", "checks/pay_check.txt", "checks/wiring/till.txt", "engine/pay.txt"])
    world.builder_job()

    world.ask_for_mounts()

    assert world.mounted() == {".": "read", "engine": "write", "checks/wiring": "write"}
    assert world.masked() == [".git"]
    assert world.capability() == "builder"


def test_a_builder_run_that_changed_a_test_fails(tmp_path):
    world = JobWorld(tmp_path)
    world.builder_job()

    world.check_changes(["engine/pay.txt", "checks/wiring/till.txt", "checks/pay_check.txt"])

    assert world.code == 1
    assert world.said("checks/pay_check.txt")
    assert not world.said("engine/pay.txt")
