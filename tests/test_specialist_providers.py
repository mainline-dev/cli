"""Mainline story DF4AA0E9, a specialist can run on OpenAI, Anthropic or
OpenRouter, and story 34DF7313, or on DeepSeek's own platform. The job names the provider and the model. The specialist talks to
that provider itself, with no coding agent's program between them."""

import pytest
from dsl import SpecialistWorld
from stand_in import KEYS

CHOICES = [
    ("openai", "gpt-6.2-sol"),
    ("anthropic", "claude-opus-5-5"),
    ("openrouter", "x-ai/grok-4.7"),
    ("deepseek", "deepseek-flash"),
]


@pytest.mark.parametrize(("provider", "model"), CHOICES)
def test_the_job_goes_to_the_chosen_provider(tmp_path, provider, model):
    world = SpecialistWorld(tmp_path)
    world.job(provider=provider, model=model)
    world.tester_will_try("Write", {"file_path": "checks/pay_by_card_check.txt", "content": "pays by card, once\n"})

    world.run("tester")

    assert world.code == 0
    assert world.asked() == [(provider, model)]
    assert world.tester_worked_on() == ["Pay by card"]
    assert world.holds("checks/pay_by_card_check.txt") == "pays by card, once\n"


@pytest.mark.parametrize(("provider", "model"), CHOICES)
def test_without_the_right_key_nothing_runs(tmp_path, provider, model):
    world = SpecialistWorld(tmp_path)
    world.job(provider=provider, model=model)
    others = {name: "a key" for each, name in KEYS.items() if each != provider}

    world.run("tester", env=others)

    assert world.code == 2
    assert world.said(KEYS[provider])
    assert not any(world.said(name) for name in others)
    assert world.asked() == []


def test_a_job_for_a_provider_nobody_knows_starts_no_run(tmp_path):
    world = SpecialistWorld(tmp_path)
    world.job(provider="somebody")

    world.run("tester")

    assert world.code == 2
    assert world.said("somebody")
    assert world.asked() == []


def test_a_job_that_names_no_provider_runs_on_anthropic(tmp_path):
    world = SpecialistWorld(tmp_path)
    world.job(model="claude-opus-5-5")

    world.run("tester")

    assert world.asked() == [("anthropic", "claude-opus-5-5")]


@pytest.mark.parametrize(("provider", "model"), CHOICES)
def test_the_same_limits_hold_on_every_provider(tmp_path, provider, model):
    world = SpecialistWorld(tmp_path)
    world.folder_with({"checks/pay_check.txt": "pays by card", "engine/pay.txt": "takes the money"})
    world.job(provider=provider, model=model, may_read=["checks", "engine"], may_edit=["checks"])
    world.tester_will_try("Write", {"file_path": "engine/pay.txt", "content": "takes nothing"})
    world.tester_will_try(
        "Edit", {"file_path": "checks/../engine/pay.txt", "old_string": "money", "new_string": "bell"}
    )
    world.tester_will_try("Write", {"file_path": "{folder}/engine/new.txt", "content": "x"})
    world.tester_will_try("Bash", {"command": "rm engine/pay.txt"})

    world.run("tester")

    assert world.tester_was() == ["refused"] * 4
    assert world.holds("engine/pay.txt") == "takes the money"
    assert world.holds("engine/new.txt") is None
    assert all("may change only: checks" in told for told in world.told_after_each_try()[:3])


@pytest.mark.parametrize(("provider", "model"), CHOICES)
def test_the_answer_says_which_provider_and_model_ran(tmp_path, provider, model):
    world = SpecialistWorld(tmp_path)
    world.job(provider=provider, model=model)
    world.model_serves(f"{model}-20261201", tokens_in=1000, tokens_out=100)

    world.run("tester")

    assert (world.answer()["provider"], world.answer()["model"]) == (provider, f"{model}-20261201")
