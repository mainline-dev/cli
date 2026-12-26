"""Mainline story 1F9BE41C, a refactoring agent tidies a story's code after it
goes green. It works in two steps, each a job of its own. First it suggests
refactorings in the code the story touched, and changes nothing. Then, for
each one a developer picked, it makes that refactoring with the tests
locked."""

from dsl import JobWorld, SpecialistWorld

DIFF = """diff --git a/engine/pay.txt b/engine/pay.txt
--- a/engine/pay.txt
+++ b/engine/pay.txt
@@ -1 +1,2 @@
+  takes the money
diff --git a/checks/pay_check.txt b/checks/pay_check.txt
--- a/checks/pay_check.txt
+++ b/checks/pay_check.txt
@@ -0,0 +1 @@
+pays by card
"""


def a_refactorer(tmp_path, step="suggest"):
    world = SpecialistWorld(tmp_path)
    world.folder_with(
        {
            "engine/pay.txt": "opens the till\n  takes the money\nshuts the till\n",
            "engine/bell.txt": "rings the bell\n",
            "checks/pay_check.txt": "pays by card\n",
        }
    )
    world.refactorer_job(step=step)
    if step == "suggest":
        world.diff(DIFF)
    return world


def test_the_refactorer_suggests_and_changes_nothing(tmp_path):
    world = a_refactorer(tmp_path)
    world.refactorer_suggests(
        "Extract Function",
        path="engine/pay.txt",
        quote="takes the money",
        what="Give taking the money a name.",
        reason="Two things use it.",
    )
    world.refactorer_will_try("Read", {"file_path": "engine/pay.txt"})
    world.refactorer_will_try("Edit", {"file_path": "engine/pay.txt"})

    world.run("refactorer")

    assert world.code == 0
    assert world.refactorer_was_told("+  takes the money")
    assert world.refactorer_was() == ["allowed", "refused"]
    assert world.refactorer_was_given() == ["Read", "hand_in", "list_files", "search_files"]
    assert world.answer()["refactorings"] == [
        {
            "refactoring": "Extract Function",
            "what": "Give taking the money a name.",
            "reason": "Two things use it.",
            "path": "engine/pay.txt",
            "line": 2,
        }
    ]


def test_the_first_five_suggestions_are_kept(tmp_path):
    world = a_refactorer(tmp_path)
    for number in range(1, 8):
        world.refactorer_suggests(f"Number {number}", path="engine/pay.txt", quote="opens the till")

    world.run("refactorer")

    assert world.suggestions() == [f"Number {number}" for number in range(1, 6)]


def test_only_application_code_the_story_touched_is_suggested(tmp_path):
    world = a_refactorer(tmp_path)
    world.refactorer_suggests("Not touched", path="engine/bell.txt", quote="rings the bell")
    world.refactorer_suggests("A test", path="checks/pay_check.txt", quote="pays by card")
    world.refactorer_suggests("Not there", path="engine/pay.txt", quote="gives the money back")
    world.refactorer_suggests("Good", path="engine/pay.txt", quote="shuts the till")

    world.run("refactorer")

    assert world.suggestions() == ["Good"]
    assert world.answer()["dropped"] == 3


def test_a_job_that_changes_nothing_says_where_to_suggest(tmp_path):
    world = a_refactorer(tmp_path)
    world.refactorer_job(may_edit=[], may_suggest_in=["engine"])
    world.refactorer_suggests("A test", path="checks/pay_check.txt", quote="pays by card")
    world.refactorer_suggests("Good", path="engine/pay.txt", quote="shuts the till")
    world.refactorer_will_try("Edit", {"file_path": "engine/pay.txt"})

    world.run("refactorer")

    assert world.suggestions() == ["Good"]
    assert world.answer()["dropped"] == 1
    assert world.refactorer_was_told("You may suggest refactorings in: engine.")
    assert world.refactorer_was() == ["refused"]


def test_a_suggestion_takes_no_note(tmp_path):
    world = a_refactorer(tmp_path)
    world.note("Please tidy the till.")

    world.run("refactorer")

    assert world.code == 2
    assert world.said("note")
    assert not world.refactorer_ran()


def test_the_refactorer_does_only_what_was_picked(tmp_path):
    world = a_refactorer(tmp_path, step="do")
    world.developer_picks("Extract Function", path="engine/pay.txt", line=2, what="Give taking the money a name.")
    world.refactorer_finishes(done=True, said="Taking the money has a name.")
    world.refactorer_will_try("Edit", {"file_path": "engine/pay.txt"})
    world.refactorer_will_try("Edit", {"file_path": "engine/bell.txt"})

    world.run("refactorer")

    assert world.code == 0
    assert world.refactorer_was_told("Extract Function")
    assert world.refactorer_was_told("Give taking the money a name.")
    assert world.refactorer_was_told("engine/pay.txt, line 2")
    assert world.refactorer_was() == ["allowed", "allowed"]
    assert [world.answer()[part] for part in ("refactoring", "done", "said")] == [
        "Extract Function",
        True,
        "Taking the money has a name.",
    ]


def test_nothing_is_done_without_one_whole_pick(tmp_path):
    for number, pick in enumerate((None, "tidy the till", "[]", '{"refactoring": "Extract Function"}')):
        (tmp_path / str(number)).mkdir()
        world = a_refactorer(tmp_path / str(number), step="do")
        if pick is not None:
            world.note(pick)

        world.run("refactorer")

        assert world.code == 2
        assert world.said("pick")
        assert not world.refactorer_ran()


def test_the_refactorer_cannot_edit_tests(tmp_path):
    world = a_refactorer(tmp_path, step="do")
    world.developer_picks("Rename Function", path="engine/pay.txt", line=1)
    world.refactorer_finishes(done=False, said="A check calls it by its old name.")
    world.refactorer_will_try("Edit", {"file_path": "checks/pay_check.txt"})
    world.refactorer_will_try("Bash", {"command": "true"})

    world.run("refactorer")

    assert world.refactorer_was() == ["refused", "refused"]
    assert world.showed("Edit", "refused")
    assert [world.answer()[part] for part in ("done", "said")] == [False, "A check calls it by its old name."]


def test_a_run_that_hands_nothing_in_is_not_done(tmp_path):
    world = a_refactorer(tmp_path, step="do")
    world.developer_picks("Rename Function", path="engine/pay.txt", line=1)

    world.run("refactorer")

    assert world.answer()["done"] is False


def test_the_refactorers_container_can_write_only_once_something_is_picked(tmp_path):
    given = {}
    for step in ("suggest", "do"):
        (tmp_path / step).mkdir()
        world = JobWorld(tmp_path / step)
        world.checkout_with([".git/HEAD", "checks/pay_check.txt", "checks/wiring/till.txt", "engine/pay.txt"])
        world.refactorer_job(step=step)
        world.ask_for_mounts()
        given[step] = world.mounted()

    assert given == {
        "suggest": {".": "read", "engine": "read", "checks/wiring": "read"},
        "do": {".": "read", "engine": "write", "checks/wiring": "write"},
    }


def test_a_suggestion_that_changed_anything_fails_the_run(tmp_path):
    codes = {}
    for step in ("suggest", "do"):
        (tmp_path / step).mkdir()
        world = JobWorld(tmp_path / step)
        world.refactorer_job(step=step)
        world.check_changes(["engine/pay.txt"])
        codes[step] = world.code

    assert codes == {"suggest": 1, "do": 0}


def test_only_a_suggestion_has_commits_to_show(tmp_path):
    shown = {}
    for step in ("suggest", "do"):
        (tmp_path / step).mkdir()
        world = JobWorld(tmp_path / step)
        world.refactorer_job(step=step)
        world.ask_for_commits()
        shown[step] = (world.code, world.output)

    assert shown == {"suggest": (0, ["a" * 40]), "do": (0, [])}


def test_a_refactorers_job_says_which_step_it_is(tmp_path):
    for parts in ({"without": ["step"]}, {"step": "everything"}):
        world = JobWorld(tmp_path)
        world.refactorer_job(**parts)

        world.ask_for_commits()

        assert world.code == 2
        assert world.said("step")
