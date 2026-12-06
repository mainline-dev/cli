"""Each agent runs on Claude through the Agent SDK, kept to its own files,
and reports the model it ran on and what it cost."""

from dsl import AgentWorld


def test_an_agent_reports_the_model_it_ran_on_and_its_cost():
    world = AgentWorld("builder", model="claude-fable-5-2", cost_usd=0.37)

    assert world.run() == {"model": "claude-fable-5-2", "cost_usd": 0.37}


def test_an_agent_is_told_its_one_scenario():
    world = AgentWorld("tester")
    world.run()

    assert world.told_about_the_scenario()


def test_the_builder_is_refused_the_tests():
    world = AgentWorld("builder", script=[
        ("Edit", {"file_path": "features/pay.feature"}),
        ("Edit", {"file_path": "lib/checkout.rb"}),
    ])

    world.run()

    assert world.decisions() == ["refused", "allowed"]
    assert world.refusals_recorded() == [{"role": "builder", "tool": "Edit", "path": "features/pay.feature"}]


def test_the_tester_is_refused_the_source_though_reading_never_asks():
    world = AgentWorld("tester", script=[("Read", {"file_path": "lib/checkout.rb"})])

    world.run()

    assert world.decisions() == ["refused"]
    assert len(world.refusals_recorded()) == 1


def test_the_tester_runs_the_repositorys_scenario_command():
    world = AgentWorld("tester", script=[("Bash", {"command": "scripts/scenario_test.sh 'Pay by card'"})])

    world.run()

    assert world.decisions() == ["allowed"]


def test_the_tester_is_told_its_brief():
    world = AgentWorld("tester")
    world.run(brief={"acceptance": "test/acceptance", "naming": "Name each test exactly as its scenario.",
                     "tester_may_edit": ["test/acceptance", "test/dsl"], "dsl_steps": ["visit_map(map)"]})

    assert world.told("visit_map(map)")
    assert world.told("test/acceptance")
    assert world.told("Name each test exactly as its scenario.")


def test_the_tester_gives_a_reason_for_each_existing_test_it_changed():
    changed = [{"file": "test/test_pay.rb", "test": "pays by invoice", "reason": "chooses a card"}]
    world = AgentWorld("tester", structured={"changed_tests": changed})

    assert world.run()["changed_tests"] == changed
    assert "changed_tests" in str(world.claude.options.output_format)
