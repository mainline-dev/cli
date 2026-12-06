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
