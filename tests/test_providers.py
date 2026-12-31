"""What a specialist does when its provider is slow, refuses, or answers with
something other than a finished turn. On every provider the run ends with an
outcome a person can act on."""

import pytest
from dsl import SpecialistWorld
from stand_in import KEYS

ALL = pytest.mark.parametrize("provider", list(KEYS))


def a_tester(tmp_path, provider):
    world = SpecialistWorld(tmp_path)
    world.folder_with({"checks/pay_check.txt": "pays by card"})
    world.job(provider=provider, model="the-model")
    return world


@ALL
def test_a_busy_provider_is_asked_again(tmp_path, provider):
    world = a_tester(tmp_path, provider)
    world.provider_answers_first_with(429, 503)

    world.run("tester")

    assert world.answer()["outcome"] == "finished"
    assert world.waited() == [2, 8]


@ALL
def test_a_provider_that_stays_busy_stops_the_run(tmp_path, provider):
    world = a_tester(tmp_path, provider)
    world.provider_answers_first_with(503, 503, 503, 503)

    world.run("tester")

    assert world.answer()["outcome"].startswith("stopped: ")
    assert "503" in world.answer()["outcome"]


@ALL
def test_a_key_the_provider_refuses_is_not_tried_twice_or_shown(tmp_path, provider):
    world = a_tester(tmp_path, provider)

    world.run("tester", env={KEYS[provider]: "sk-mistyped"})

    assert "401" in world.answer()["outcome"]
    assert world.waited() == []
    assert not world.said("sk-mistyped")


@ALL
def test_a_turn_that_was_cut_short_is_not_finished(tmp_path, provider):
    world = a_tester(tmp_path, provider)
    world.model_runs_out_of_room()

    world.run("tester")

    assert world.answer()["outcome"].startswith("stopped: the model was cut short")


@ALL
def test_a_model_that_never_stops_is_stopped(tmp_path, provider):
    world = a_tester(tmp_path, provider)
    for _ in range(400):
        world.tester_will_try("Read", {"file_path": "checks/pay_check.txt"})

    world.run("tester")

    assert world.answer()["outcome"] == "stopped: not done after 150 turns"


@ALL
def test_a_call_with_parts_missing_can_be_made_again(tmp_path, provider):
    world = a_tester(tmp_path, provider)
    world.tester_will_try("Write", {"file_path": "checks/new.txt"})
    world.tester_will_try("Write", {"file_path": "checks/new.txt", "content": "x"})

    world.run("tester")

    assert "not well formed" in world.told_after_each_try()[0]
    assert world.holds("checks/new.txt") == "x"


@pytest.mark.parametrize("provider", ["openai", "openrouter"])
def test_a_call_that_is_not_json_can_be_made_again(tmp_path, provider):
    world = a_tester(tmp_path, provider)
    world.tester_will_garble_a_call("Write")

    world.run("tester")

    assert "could not be read" in world.told_after_each_try()[0]
    assert world.answer()["outcome"] == "finished"


def test_openrouters_own_cost_is_the_runs_cost(tmp_path):
    world = a_tester(tmp_path, "openrouter")
    world.tester_will_try("Read", {"file_path": "checks/pay_check.txt"})
    world.each_turn_costs(0.015)

    world.run("tester")

    assert world.answer()["cost_usd"] == 0.03


@pytest.mark.parametrize("provider", ["openai", "anthropic", "deepseek"])
def test_a_cost_nobody_knows_is_left_out(tmp_path, provider):
    world = a_tester(tmp_path, provider)

    world.run("tester")

    assert "cost_usd" not in world.answer()
    assert world.answer()["tokens"] == {"in": 1000, "out": 100}


def test_claudes_cached_tokens_are_counted_at_their_own_price(tmp_path):
    world = a_tester(tmp_path, "anthropic")
    world.model_serves("claude-opus-5-5", tokens_in=100_000, tokens_out=10_000)
    world.tokens_cached(read=1_000_000, written=100_000)

    world.run("tester")

    assert world.answer()["cost_usd"] == 1.3
    assert world.answer()["tokens"] == {"in": 1_200_000, "out": 10_000}


def test_openrouter_is_told_to_use_no_host_that_keeps_the_code(tmp_path):
    world = a_tester(tmp_path, "openrouter")

    world.run("tester")

    assert world.model_saw('"data_collection": "deny"')


@pytest.mark.parametrize(
    ("provider", "model", "cached"),
    [
        ("anthropic", "claude-opus-5-5", True),
        ("openrouter", "anthropic/claude-opus-5.5", True),
        ("openrouter", "x-ai/grok-4.7", False),
        ("openai", "gpt-6.2-sol", False),
        ("deepseek", "deepseek-flash", False),
    ],
)
def test_claude_is_asked_to_cache_the_conversation(tmp_path, provider, model, cached):
    world = a_tester(tmp_path, provider)
    world.job(provider=provider, model=model)

    world.run("tester")

    assert world.model_saw('"cache_control": {"type": "ephemeral"}') == cached


def test_claude_is_told_which_calls_were_refused(tmp_path):
    world = a_tester(tmp_path, "anthropic")
    world.tester_will_try("Read", {"file_path": "../secrets.txt"})
    world.tester_will_try("Read", {"file_path": "checks/pay_check.txt"})

    world.run("tester")

    assert world.provider.marked_refused == [True, False]
