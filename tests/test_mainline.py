"""The runner reaches Mainline only through the MCP tools any coding agent
would use."""

from dsl import STORY_ID, MainlineWorld


def test_claiming_takes_the_waiting_story_and_starts_it():
    world = MainlineWorld()
    world.story_handed_over("Shoppers can pay")

    story = world.claim()

    assert (story["id"], story["title"]) == (STORY_ID, "Shoppers can pay")
    assert world.started() == [STORY_ID]


def test_nothing_is_claimed_when_nothing_is_waiting():
    world = MainlineWorld()

    assert world.claim() is None
    assert world.said("No story is waiting")
    assert world.started() == []


def test_mainlines_refusal_is_passed_on():
    world = MainlineWorld()
    world.story_handed_over()

    assert world.claim(remote="git@github.com:someone/else.git") is None
    assert world.said("No team's GitHub app can see that repo.")


def test_the_feature_file_comes_from_mainline():
    world = MainlineWorld()

    assert world.mainline.feature_file(STORY_ID).startswith("Feature: Shoppers can pay")


def test_what_mainline_cant_take_yet_goes_in_the_runs_log_and_a_flag_is_said():
    world = MainlineWorld()

    world.mainline.record(STORY_ID, "refused", {"role": "builder", "tool": "Edit", "path": "features/pay.feature"})
    world.mainline.flag(STORY_ID, {"scenario": "Pay by card", "why": "steps-pass-before-code"})

    assert world.logged("features/pay.feature")
    assert not world.said("features/pay.feature")
    assert world.said("steps-pass-before-code")


def test_a_sign_in_that_can_claim_stories_is_ready():
    assert MainlineWorld().mainline.can_claim()


def test_a_sign_in_without_the_claim_tool_is_told_why():
    world = MainlineWorld()
    world.fake.server.remove_tool("claim_next_story")

    assert not world.mainline.can_claim()
    assert world.said("allow coding agents to write")


def test_whether_a_scenario_landed_is_asked_of_trunk_until_mainline_can_say():
    from mainline_cli.mainline import Mainline

    asked = []
    mainline = Mainline(connect=None, say=lambda line: None, landed=lambda message: asked.append(message) or True)

    assert mainline.scenario_landed({"id": STORY_ID}, "Pay by card")
    assert asked == ["[04BE01C9] Pay by card"]


def test_a_story_is_read_by_its_id():
    world = MainlineWorld()

    assert world.mainline.story(STORY_ID) == {"id": STORY_ID, "title": "Shoppers can pay"}


def test_whether_a_scenario_was_stashed_is_asked_of_the_stash_until_mainline_can_say():
    from mainline_cli.mainline import Mainline

    asked = []
    mainline = Mainline(connect=None, say=lambda line: None, stashed=lambda message: asked.append(message) or True)

    assert mainline.scenario_stashed({"id": STORY_ID}, "Pay by card")
    assert asked == ["mainline: 04BE01C9 / Pay by card"]
