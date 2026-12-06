"""Mainline story 04BE01C9, a team member can run a handed-over story
locally with one command."""

from dsl import STORY_ID, World


def test_one_command_runs_the_handed_over_story():
    world = World()
    world.story_handed_over(["Pay by card", "Pay by invoice"])

    world.run()

    assert world.claimed() == [STORY_ID]
    assert world.work_done() == [
        ("tester", "Pay by card"),
        ("builder", "Pay by card"),
        ("tester", "Pay by invoice"),
        ("builder", "Pay by invoice"),
    ]


def test_red_first_or_stop():
    world = World()
    world.story_handed_over(["Pay by card", "Pay by invoice"])
    world.steps_already_pass("Pay by card")

    world.run()

    assert world.flagged() == ["Pay by card"]
    assert world.work_done() == [("tester", "Pay by card")]
    assert world.commits() == []


def test_the_builder_cant_change_the_tests():
    world = World()
    world.story_handed_over(["Pay by card"])

    feature = world.builder_tries("Edit", {"file_path": "features/pay.feature"})
    steps = world.builder_tries("Write", {"file_path": "features/step_definitions/pay_steps.rb"})
    code = world.builder_tries("Edit", {"file_path": "lib/checkout.rb"})

    assert (feature, steps, code) == ("refused", "refused", "allowed")
    assert world.refusals_recorded() == [
        {"role": "builder", "tool": "Edit", "path": "features/pay.feature"},
        {"role": "builder", "tool": "Write", "path": "features/step_definitions/pay_steps.rb"},
    ]


def test_each_scenario_lands_on_trunk_once_green():
    world = World()
    world.story_handed_over(["Pay by card", "Pay by invoice"])

    world.run()

    assert world.commits() == ["[04BE01C9] Pay by card", "[04BE01C9] Pay by invoice"]
    assert world.commits_recorded() == [
        {"scenario": "Pay by card", "sha": "sha1"},
        {"scenario": "Pay by invoice", "sha": "sha2"},
    ]


def test_nothing_lands_while_the_full_suite_is_red():
    world = World()
    world.story_handed_over(["Pay by card", "Pay by invoice"])
    world.suite_is_red()

    world.run()

    assert world.commits() == []
    assert world.work_done() == [("tester", "Pay by card"), ("builder", "Pay by card")]


def test_nothing_lands_when_the_builder_leaves_the_scenario_failing():
    world = World()
    world.story_handed_over(["Pay by card"])
    world.builder_leaves_it_failing()

    world.run()

    assert world.commits() == []


def test_every_agent_run_records_its_model_and_says_what_it_cost():
    world = World()
    world.story_handed_over(["Pay by card"])
    world.agents_cost(tester=0.42, builder=1.5, model="claude-fable-5-2")

    world.run()

    assert world.agent_runs_recorded() == [
        {"role": "tester", "scenario": "Pay by card", "model": "claude-fable-5-2", "cost_usd": 0.42},
        {"role": "builder", "scenario": "Pay by card", "model": "claude-fable-5-2", "cost_usd": 1.5},
    ]
    assert world.said_cost_of(1.92)


def test_the_agents_work_from_mainlines_feature_file():
    world = World()
    world.story_handed_over(["Pay by card"])

    world.run()

    assert world.feature_placed() == "Feature: Shoppers can pay"


def test_nothing_is_claimed_in_a_repo_that_is_not_ready():
    world = World()
    world.story_handed_over(["Pay by card"])
    world.repo_not_ready("Commit or put away your changes first.")

    world.run()

    assert world.claimed() == []
    assert world.said("Commit or put away your changes first.")


def test_with_nothing_waiting_the_runner_leaves_mainlines_reason_to_stand_alone():
    world = World()

    world.run()

    assert world.claimed() == []
    assert world.output == []


def test_a_stopped_run_puts_its_work_away_so_the_next_run_starts_clean():
    for stop in ("steps_already_pass", "builder_leaves_it_failing", "suite_is_red"):
        world = World()
        world.story_handed_over(["Pay by card"])
        if stop == "steps_already_pass":
            world.steps_already_pass("Pay by card")
        else:
            getattr(world, stop)()

        world.run()

        assert world.put_away() == ["mainline: 04BE01C9 / Pay by card"], stop


def test_a_run_that_lands_everything_puts_nothing_away():
    world = World()
    world.story_handed_over(["Pay by card"])

    world.run()

    assert world.put_away() == []


def test_a_story_that_changes_what_existing_scenarios_promise_is_flagged_not_built():
    world = World()
    world.story_handed_over(["Pay by card"])
    world.tester_changes_existing_tests({"file": "test/test_pay.rb", "tests": ["pays by invoice"]})

    world.run()

    assert world.flags() == [{"scenario": "Pay by card", "why": "changes-existing-scenarios",
                              "affected": [{"file": "test/test_pay.rb", "tests": ["pays by invoice"]}]}]
    assert world.work_done() == [("tester", "Pay by card")]
    assert world.commits() == []
    assert world.put_away() == ["mainline: 04BE01C9 / Pay by card"]


def test_nothing_lands_if_an_existing_test_was_changed_while_building():
    world = World()
    world.story_handed_over(["Pay by card"])
    world.builder_changes_existing_tests({"file": "test/lib/test_checkout.rb", "tests": ["totals"]})

    world.run()

    assert world.commits() == []
    assert [flag["why"] for flag in world.flags()] == ["changes-existing-scenarios"]


def test_a_test_switched_off_or_always_true_stops_the_run():
    world = World()
    world.story_handed_over(["Pay by card"])
    world.tester_weakens_a_test({"file": "test/test_pay.rb", "line": "skip", "why": "skip"})

    world.run()

    assert [flag["why"] for flag in world.flags()] == ["weakened-test"]
    assert world.work_done() == [("tester", "Pay by card")]
    assert world.commits() == []


def test_the_tester_never_starts_while_the_tests_section_names_something_missing():
    world = World()
    world.story_handed_over(["Pay by card"])
    world.tests_setup_breaks_after_claiming("test/acceptance is missing.")

    world.run()

    assert world.work_done() == []
    assert world.said("Stopped before the tester: test/acceptance is missing.")


def test_the_tester_is_briefed_with_the_dsl_steps_before_each_scenario():
    world = World()
    world.story_handed_over(["Pay by card", "Pay by invoice"])
    world.repo_has_dsl_steps(["pay_by_card", "pay_by_invoice"])

    world.run()

    assert world.steps_briefed_to("tester") == [["pay_by_card", "pay_by_invoice"]] * 2
    assert world.steps_briefed_to("builder") == []


def test_a_scenario_already_on_trunk_is_skipped():
    world = World()
    world.story_handed_over(["Pay by card", "Pay by invoice"])
    world.already_landed("Pay by card")

    world.run()

    assert world.work_done() == [("tester", "Pay by invoice"), ("builder", "Pay by invoice")]
    assert world.said("'Pay by card' already landed.")


def test_a_story_in_progress_is_picked_up_where_it_stopped_not_claimed_again():
    world = World()
    world.story_in_progress(["Pay by card", "Pay by invoice"])
    world.already_landed("Pay by card")

    world.run()

    assert world.claimed() == []
    assert world.work_done() == [("tester", "Pay by invoice"), ("builder", "Pay by invoice")]


def test_a_claimed_story_stays_in_progress_until_every_scenario_lands():
    stopped = World()
    stopped.story_handed_over(["Pay by card"])
    stopped.builder_leaves_it_failing()
    stopped.run()

    finished = World()
    finished.story_handed_over(["Pay by card"])
    finished.run()

    assert (stopped.in_progress(), finished.in_progress()) == (STORY_ID, None)


def test_status_shows_each_scenario_of_the_story_in_progress():
    world = World()
    world.story_in_progress(["Pay by card", "Pay by invoice", "Pay by voucher"])
    world.already_landed("Pay by card")
    world.already_stashed("Pay by invoice")

    assert world.status() == [("landed", "Pay by card"), ("stashed", "Pay by invoice"),
                              ("not started", "Pay by voucher")]


def test_status_with_no_story_in_progress_says_so():
    world = World()

    assert world.status() == []
    assert world.said("No story is in progress in this clone.")


def test_each_landed_scenario_notes_its_changed_existing_tests_with_reasons_for_the_walkthrough():
    world = World()
    world.story_handed_over(["Pay by card"])
    world.existing_tests_gain_lines({"file": "test/test_pay.rb", "tests": ["pays by invoice", "refunds"]})
    world.tester_gives_reasons([{"file": "test/test_pay.rb", "test": "pays by invoice", "reason": "chooses a card"}])
    world.advice_says("test_pay.rb looks weaker")

    world.run()

    assert world.walkthrough() == [{
        "scenario": "Pay by card", "sha": "sha1",
        "changed_tests": [
            {"file": "test/test_pay.rb", "test": "pays by invoice", "reason": "chooses a card"},
            {"file": "test/test_pay.rb", "test": "refunds", "reason": "no reason given"},
        ],
        "advice": "test_pay.rb looks weaker",
    }]
