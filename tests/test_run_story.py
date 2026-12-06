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
