"""Mainline story 8836F648, a reviewer agent leaves a few heads-ups, with
sources, before the walkthrough. `mainline-specialist reviewer JOB` reads a
story's diff, its scenarios and the checkout, and changes nothing. Each
heads-up quotes its source. The quote is looked for there, then left behind:
the answer says where it is and never holds the code."""

from dsl import JobWorld, SpecialistWorld

SHA = "a" * 40


def a_reviewer(tmp_path):
    world = SpecialistWorld(tmp_path)
    world.folder_with({"engine/pay.txt": "opens the till\n  takes the money\nshuts the till\n"})
    world.reviewer_job(scenarios=["Pay by card", "Pay by invoice"], plays=["Name each check for its scenario."])
    world.diff("+  takes the money")
    return world


def test_the_reviewer_sees_the_diff_and_every_scenario(tmp_path):
    world = a_reviewer(tmp_path)

    world.run("reviewer")

    assert world.code == 0
    assert world.reviewer_was_told("+  takes the money")
    assert world.reviewer_was_told("When they pay by card")
    assert world.reviewer_was_told("When they pay by invoice")
    assert world.reviewer_was_told("Name each check for its scenario.")


def test_the_reviewer_is_refused_the_builders_notes(tmp_path):
    world = a_reviewer(tmp_path)
    world.note("I made the till open first, which is the best way.")

    world.run("reviewer")

    assert world.code == 2
    assert world.said("note")
    assert not world.reviewer_ran()


def test_the_reviewer_reads_and_changes_nothing(tmp_path):
    world = a_reviewer(tmp_path)
    world.reviewer_will_try("Read", {"file_path": "engine/pay.txt"})
    world.reviewer_will_try("Edit", {"file_path": "engine/pay.txt"})
    world.reviewer_will_try("Write", {"file_path": "engine/new.txt", "content": "x"})

    world.run("reviewer")

    assert world.reviewer_was() == ["allowed", "refused", "refused"]
    assert world.reviewer_was_given() == ["Read", "hand_in", "list_files", "search_files"]


def test_a_heads_up_says_where_its_source_is_and_leaves_the_code_behind(tmp_path):
    world = a_reviewer(tmp_path)
    world.reviewer_leaves(
        "No check takes the money twice.",
        reason="A shopper could pay twice.",
        code="engine/pay.txt",
        quote="takes the money\nshuts the till",
    )

    world.run("reviewer")

    assert world.answer()["heads_ups"] == [
        {
            "heads_up": "No check takes the money twice.",
            "reason": "A shopper could pay twice.",
            "source": {"kind": "code", "path": "engine/pay.txt", "line": 2},
        }
    ]


def test_no_part_of_the_answer_holds_the_code(tmp_path):
    world = a_reviewer(tmp_path)
    world.reviewer_leaves("No check does this twice.", code="engine/pay.txt", quote="takes the money")
    world.model_closes_with('{"heads_ups": [{"quote": "takes the money"}]}')

    world.run("reviewer")

    assert world.heads_ups() == ["No check does this twice."]
    assert "takes the money" not in str(world.answer())


def test_a_heads_up_can_quote_a_scenario_or_a_play(tmp_path):
    world = a_reviewer(tmp_path)
    world.reviewer_leaves("Nothing checks an invoice.", scenario="Pay by invoice", quote="When they pay by invoice")
    world.reviewer_leaves("One check has no scenario's name.", play=True, quote="Name each check")

    world.run("reviewer")

    assert world.sources() == [
        {"kind": "scenario", "name": "Pay by invoice"},
        {"kind": "play", "name": "Name each check for its scenario."},
    ]


def test_a_quote_that_does_not_check_out_is_dropped(tmp_path):
    world = a_reviewer(tmp_path)
    world.beside_the_folder({"secrets/key.txt": "the key"})
    world.reviewer_leaves("Not in the file.", code="engine/pay.txt", quote="gives the money back")
    world.reviewer_leaves("No such file.", code="engine/refund.txt", quote="takes the money")
    world.reviewer_leaves("Outside the folder.", code="../secrets/key.txt", quote="the key")
    world.reviewer_leaves("Quotes nothing.", code="engine/pay.txt", quote="  \n ")
    world.reviewer_leaves("Another scenario's words.", scenario="Pay by card", quote="When they pay by invoice")
    world.reviewer_leaves("No such play.", play=True, quote="Never take the money")
    world.reviewer_leaves("Checks out.", code="engine/pay.txt", quote="opens the till")

    world.run("reviewer")

    assert world.heads_ups() == ["Checks out."]
    assert world.answer()["dropped"] == 6


def test_the_first_five_heads_ups_that_check_out_are_kept(tmp_path):
    world = a_reviewer(tmp_path)
    world.reviewer_leaves("Made up.", code="engine/pay.txt", quote="gives the money back")
    for number in range(1, 8):
        world.reviewer_leaves(f"Number {number}.", code="engine/pay.txt", quote="opens the till")

    world.run("reviewer")

    assert world.heads_ups() == [f"Number {number}." for number in range(1, 6)]


def test_a_review_with_nothing_to_say_finishes(tmp_path):
    world = a_reviewer(tmp_path)

    world.reviewer_finds_nothing()

    world.run("reviewer")

    assert world.code == 0
    assert world.heads_ups() == []
    assert world.answer()["outcome"] == "finished"


def test_no_review_starts_without_a_diff(tmp_path):
    world = a_reviewer(tmp_path)
    world.diff("\n")

    world.run("reviewer")

    assert world.code == 2
    assert world.said("diff")
    assert not world.reviewer_ran()


def test_the_reviewers_container_can_write_nothing(tmp_path):
    world = JobWorld(tmp_path)
    world.checkout_with([".git/HEAD", "checks/pay_check.txt", "engine/pay.txt"])
    world.reviewer_job()

    world.ask_for_mounts()

    assert world.mounted() == {".": "read"}
    assert world.masked() == [".git"]
    assert world.capability() == "reviewer"


def test_the_launcher_is_told_which_commits_to_show(tmp_path):
    world = JobWorld(tmp_path)
    world.reviewer_job(commits=[SHA, "b" * 40])

    world.ask_for_commits()

    assert world.code == 0
    assert world.output == [SHA, "b" * 40]


def test_a_commit_that_is_not_a_full_hash_is_refused(tmp_path):
    world = JobWorld(tmp_path)
    world.reviewer_job(commits=[SHA, "--output=engine/pay.txt"])

    world.ask_for_commits()

    assert world.code == 2
    assert SHA not in world.output


def test_a_reviewers_job_needs_its_commits_and_scenarios(tmp_path):
    for part in ("commits", "scenarios"):
        world = JobWorld(tmp_path)
        world.reviewer_job(without=[part])

        world.ask_for_commits()

        assert world.code == 2
        assert world.said(part)


def test_the_reviewer_may_hand_in_its_heads_ups_and_the_builder_has_no_form(tmp_path):
    (tmp_path / "one").mkdir()
    (tmp_path / "two").mkdir()
    reviewer, builder = a_reviewer(tmp_path / "one"), SpecialistWorld(tmp_path / "two")
    builder.builder_job()
    reviewer.reviewer_leaves("No check takes the money twice.", code="engine/pay.txt", quote="takes the money")
    builder.builder_will_try("hand_in", {"heads_ups": []})

    reviewer.run("reviewer")
    builder.run("builder")

    assert reviewer.heads_ups() == ["No check takes the money twice."]
    assert builder.said("builder was refused: hand_in")


def test_the_answer_says_which_commit_was_reviewed(tmp_path):
    world = a_reviewer(tmp_path)
    world.checkout_is_at(SHA)

    world.run("reviewer")

    assert world.answer()["at"] == SHA


def test_a_review_that_is_never_handed_in_did_not_finish(tmp_path):
    world = a_reviewer(tmp_path)
    world.model_closes_with("It all looks fine.")

    world.run("reviewer")

    assert world.answer()["outcome"] == "stopped: no answer was handed in"


def test_a_reviewer_that_forgets_to_hand_in_is_reminded_once(tmp_path):
    world = a_reviewer(tmp_path)
    world.reviewer_leaves("No check takes the money twice.", code="engine/pay.txt", quote="takes the money")
    world.reviewer_hands_in_only_when_reminded()

    world.run("reviewer")

    assert world.heads_ups() == ["No check takes the money twice."]
    assert "hand_in" in world.told_after_each_try()[0]
