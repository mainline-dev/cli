"""The repository the runner works in, through its .mainline.toml: where the
feature files go, how to run one scenario and the full suite, and which
branch is trunk."""

import subprocess

import pytest

from mainline_cli.repo import GitRepo, NotReady
from mainline_cli.scenarios import Scenario

CONFIG = """
trunk = "master"

[tests]
acceptance = "test"
naming = "Name each test exactly as its scenario."
run_one = "grep -q {scenario} built.txt"
run_all = "test ! -f broken.txt"
dsl = ["test/dsl/*.rb"]
tester_may_edit = ["features/step_definitions"]
folders = ["features", "test"]
"""


def git(root, *args):
    return subprocess.run(["git", *args], cwd=root, check=True, capture_output=True, text=True).stdout.strip()


@pytest.fixture
def repo(tmp_path):
    git(tmp_path, "init", "-q", "-b", "master")
    git(tmp_path, "config", "user.email", "runner@example.com")
    git(tmp_path, "config", "user.name", "Runner")
    git(tmp_path, "remote", "add", "origin", "git@github.com:acme/shop.git")
    (tmp_path / ".mainline.toml").write_text(CONFIG)
    (tmp_path / "built.txt").write_text("")
    (tmp_path / "test" / "dsl").mkdir(parents=True)
    (tmp_path / "test" / "dsl" / "shop_dsl.rb").write_text("module ShopDSL\nend\n")
    (tmp_path / "features" / "step_definitions").mkdir(parents=True)
    (tmp_path / "features" / "step_definitions" / "shop_steps.rb").write_text("")
    git(tmp_path, "add", "-A")
    git(tmp_path, "commit", "-q", "-m", "start")
    return tmp_path


def scenario(name):
    return Scenario(name, f"Scenario: {name}")


def test_it_knows_the_remote_it_was_cloned_from(repo):
    assert GitRepo(repo).remote == "git@github.com:acme/shop.git"


def test_a_scenario_passes_when_its_command_does(repo):
    (repo / "built.txt").write_text("Pay by card\n")

    assert GitRepo(repo).scenario_passes(scenario("Pay by card"))
    assert not GitRepo(repo).scenario_passes(scenario("Pay by invoice"))


def test_the_suite_passes_when_its_command_does(repo):
    assert GitRepo(repo).suite_passes()
    (repo / "broken.txt").write_text("")
    assert not GitRepo(repo).suite_passes()


def test_mainlines_feature_file_goes_where_git_never_sees_it(repo):
    path = GitRepo(repo).place_feature({"id": "04be01c9-d99e"}, "Feature: from Mainline\n")

    assert (repo / path).read_text() == "Feature: from Mainline\n"
    assert git(repo, "status", "--porcelain") == ""
    assert GitRepo(repo).not_ready() is None


def test_a_commit_lands_on_trunk_with_everything_changed(repo):
    (repo / "checkout.rb").write_text("class Checkout; end\n")

    sha = GitRepo(repo).commit_to_trunk("[04BE01C9] Pay by card")

    assert git(repo, "log", "-1", "--format=%h %s") == f"{sha} [04BE01C9] Pay by card"
    assert git(repo, "status", "--porcelain") == ""


def test_it_wont_start_off_trunk_or_with_work_not_committed(repo):
    assert GitRepo(repo).not_ready() is None

    (repo / "notes.txt").write_text("half done\n")
    assert GitRepo(repo).not_ready() == "Commit or put away your changes first."

    (repo / "notes.txt").unlink()
    git(repo, "checkout", "-q", "-b", "spike")
    assert GitRepo(repo).not_ready() == "Switch to master first."


def test_it_needs_a_mainline_toml(tmp_path):
    with pytest.raises(NotReady, match=".mainline.toml"):
        GitRepo(tmp_path)


def test_its_layout_is_what_the_guards_keep_each_agent_to(repo):
    layout = GitRepo(repo).layout

    assert (layout.steps, layout.tests) == (("features/step_definitions",), ("features", "test"))


def test_what_the_tester_may_edit_can_be_several_folders(repo):
    (repo / ".mainline.toml").write_text(CONFIG.replace(
        'tester_may_edit = ["features/step_definitions"]', 'tester_may_edit = ["test/acceptance", "test/dsl"]'))
    layout = GitRepo(repo).layout

    assert (layout.is_steps("test/dsl/mainline_dsl.rb"), layout.is_steps("test/lib/test_x.rb")) == (True, False)


def test_it_names_what_its_tests_section_is_missing(repo):
    (repo / ".mainline.toml").write_text('trunk = "master"\n\n[tests]\nrun_one = "true"\n')

    with pytest.raises(NotReady, match="tests.run_all"):
        GitRepo(repo)


def test_putting_work_away_stashes_it_all_but_keeps_mainlines_feature_file(repo):
    git_repo = GitRepo(repo)
    feature = git_repo.place_feature({"id": "04be01c9-d99e"}, "Feature: from Mainline\n")
    (repo / "built.txt").write_text("half done\n")
    (repo / "new_test.rb").write_text("it 'works'\n")

    git_repo.put_away("mainline: 04BE01C9 / Pay by card")

    assert git(repo, "status", "--porcelain") == ""
    assert git(repo, "stash", "list", "--format=%s").endswith("mainline: 04BE01C9 / Pay by card")
    assert (repo / feature).exists()


EXISTING = """describe 'Paying' do
  it 'pays by card' do
    pay_by_card
    assert_paid
  end

  it 'pays by invoice' do
    pay_by_invoice
    assert_paid
  end
end
"""


def with_existing_test(repo):
    (repo / "test" / "test_pay.rb").write_text(EXISTING)
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "tests")
    return GitRepo(repo)


def test_adding_lines_to_an_existing_test_changes_nothing_it_promises(repo):
    git_repo = with_existing_test(repo)
    (repo / "test" / "test_pay.rb").write_text(EXISTING.replace("    pay_by_card\n", "    choose_card\n    pay_by_card\n"))
    (repo / "test" / "test_refund.rb").write_text("it 'refunds' do\nend\n")

    assert git_repo.existing_tests_changed() == []


def test_a_changed_or_removed_line_names_the_tests_it_was_in(repo):
    git_repo = with_existing_test(repo)
    (repo / "test" / "test_pay.rb").write_text(
        EXISTING.replace("    pay_by_card\n    assert_paid\n", "    pay_by_card\n    assert_paid_later\n")
        .replace("    pay_by_invoice\n", ""))

    assert git_repo.existing_tests_changed() == [{"file": "test/test_pay.rb", "tests": ["pays by card", "pays by invoice"]}]


def test_only_test_folders_are_held_to_it(repo):
    git_repo = with_existing_test(repo)
    (repo / "built.txt").write_text("rewritten\n")

    assert git_repo.existing_tests_changed() == []


def weakening(repo, added):
    git_repo = with_existing_test(repo)
    (repo / "test" / "test_pay.rb").write_text(EXISTING.replace("    pay_by_card\n", f"    {added}\n    pay_by_card\n"))
    return [found["why"] for found in git_repo.weakened_tests()]


def test_added_lines_that_switch_a_test_off_are_found(repo):
    assert weakening(repo, "skip") == ["skip"]


def test_an_added_bare_return_is_found(repo):
    assert weakening(repo, "return") == ["early return"]


def test_an_added_assertion_that_is_always_true_is_found(repo):
    assert weakening(repo, "assert_equal total, total") == ["always true"]


def test_ordinary_added_lines_and_words_in_strings_are_not(repo):
    assert weakening(repo, "assert_equal 3, total; visit 'skip the queue'") == []


def test_new_test_files_are_read_too(repo):
    git_repo = with_existing_test(repo)
    (repo / "test" / "test_refund.rb").write_text("it 'refunds' do\n  pending\nend\n")

    assert git_repo.weakened_tests() == [{"file": "test/test_refund.rb", "line": "pending", "why": "pending"}]


def setup_problem(repo, old, new):
    (repo / ".mainline.toml").write_text(CONFIG.replace(old, new))
    return GitRepo(repo).tests_setup_problem()


def test_a_repo_with_everything_its_tests_section_names_is_ready(repo):
    assert GitRepo(repo).tests_setup_problem() is None


def test_it_names_a_missing_acceptance_folder_or_tester_path(repo):
    assert "test/acceptance" in setup_problem(repo, 'acceptance = "test"', 'acceptance = "test/acceptance"')
    assert "test/support" in setup_problem(repo, '["features/step_definitions"]', '["test/support"]')


def test_it_names_dsl_files_that_match_nothing(repo):
    assert "spec/dsl/*.rb" in setup_problem(repo, '["test/dsl/*.rb"]', '["spec/dsl/*.rb"]')


def test_it_names_a_command_that_is_not_there(repo):
    assert "scripts/scenario_test.sh" in setup_problem(
        repo, 'run_one = "grep -q {scenario} built.txt"', 'run_one = "scripts/scenario_test.sh {scenario}"')
    assert "no-such-runner" in setup_problem(repo, 'run_all = "test ! -f broken.txt"', 'run_all = "no-such-runner"')


def test_nothing_is_claimed_while_the_tests_section_names_something_missing(repo):
    (repo / ".mainline.toml").write_text(CONFIG.replace('acceptance = "test"', 'acceptance = "test/acceptance"'))
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "config")

    assert "test/acceptance" in GitRepo(repo).not_ready()


SHOP_DSL = """module ShopDSL
  def add_to_basket(item, quantity: 1)
    driver.add(item, quantity)
  end

  def basket_total = driver.total

  def pay_by_card
    driver.pay
  end

  private

  def driver
    @driver
  end
end
"""

CHECKOUT_STEPS = """class CheckoutSteps:
    def given_a_shopper(self, name):
        pass

    def _helper(self):
        pass
"""


def test_the_dsl_step_list_is_every_public_step_with_its_arguments(repo):
    (repo / "test" / "dsl" / "shop_dsl.rb").write_text(SHOP_DSL)
    (repo / "test" / "dsl" / "steps.py").write_text(CHECKOUT_STEPS)
    (repo / ".mainline.toml").write_text(CONFIG.replace('["test/dsl/*.rb"]', '["test/dsl/*.rb", "test/dsl/*.py"]'))

    assert GitRepo(repo).dsl_steps() == [
        "add_to_basket(item, quantity: 1)", "basket_total", "pay_by_card", "given_a_shopper(name)"]


def test_the_testers_brief_is_the_tests_section_with_the_step_list(repo):
    (repo / "test" / "dsl" / "shop_dsl.rb").write_text(SHOP_DSL)

    brief = GitRepo(repo).tester_brief()

    assert (brief["acceptance"], brief["naming"], brief["tester_may_edit"]) == (
        "test", "Name each test exactly as its scenario.", ["features/step_definitions"])
    assert brief["dsl_steps"][0] == "add_to_basket(item, quantity: 1)"


def test_a_commit_message_on_trunk_counts_as_landed(repo):
    git_repo = GitRepo(repo)
    (repo / "checkout.rb").write_text("class Checkout; end\n")
    git_repo.commit_to_trunk("[04BE01C9] Pay by card")

    assert git_repo.landed("[04BE01C9] Pay by card")
    assert not git_repo.landed("[04BE01C9] Pay by invoice")


def test_the_story_in_progress_is_remembered_where_git_never_sees_it(repo):
    git_repo = GitRepo(repo)
    git_repo.remember_story({"id": "04be01c9-d99e", "title": "Shoppers can pay"})

    assert GitRepo(repo).story_in_progress() == {"id": "04be01c9-d99e", "title": "Shoppers can pay"}
    assert git(repo, "status", "--porcelain") == ""

    GitRepo(repo).forget_story()
    assert GitRepo(repo).story_in_progress() is None


def test_a_stash_named_for_a_scenario_counts_as_stashed(repo):
    git_repo = GitRepo(repo)
    (repo / "built.txt").write_text("half done\n")
    git_repo.put_away("mainline: 04BE01C9 / Pay by card")

    assert git_repo.stashed("mainline: 04BE01C9 / Pay by card")
    assert not git_repo.stashed("mainline: 04BE01C9 / Pay by invoice")


def test_existing_tests_that_gained_lines_are_named(repo):
    git_repo = with_existing_test(repo)
    (repo / "test" / "test_pay.rb").write_text(EXISTING.replace("    pay_by_card\n", "    choose_card\n    pay_by_card\n"))
    (repo / "test" / "test_refund.rb").write_text("it 'refunds' do\nend\n")

    assert git_repo.existing_tests_extended() == [{"file": "test/test_pay.rb", "tests": ["pays by card"]}]


def test_advice_is_what_the_advice_command_says(repo):
    (repo / ".mainline.toml").write_text(CONFIG + 'advice = "echo test_pay.rb looks weaker"\n')

    assert GitRepo(repo).advice() == "test_pay.rb looks weaker"


def test_there_is_no_advice_without_an_advice_command(repo):
    assert GitRepo(repo).advice() is None


def test_walkthrough_notes_gather_per_story_where_git_never_sees_them(repo):
    git_repo = GitRepo(repo)
    git_repo.note_walkthrough({"id": "04be01c9-d99e", "title": "Shoppers can pay"}, {
        "scenario": "Pay by card", "sha": "abc1234",
        "changed_tests": [{"file": "test/test_pay.rb", "test": "pays by invoice", "reason": "now chooses a card"}],
        "advice": "test_pay.rb looks weaker"})

    notes = (repo / ".mainline" / "walkthrough" / "04BE01C9.md").read_text()
    assert "pays by invoice" in notes and "now chooses a card" in notes and "test_pay.rb looks weaker" in notes
    assert git(repo, "status", "--porcelain") == ""


def with_source(repo):
    (repo / "lib").mkdir()
    (repo / "lib" / "checkout.rb").write_text("class Checkout; end\n")
    (repo / "test" / "test_helper.rb").write_text("require 'minitest'\n")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", "source")
    return GitRepo(repo)


def test_the_testers_copy_holds_only_what_it_may_read_and_mainlines_feature_file(repo):
    git_repo = with_source(repo)
    git_repo.place_feature({"id": "04be01c9-d99e"}, "Feature: from Mainline\n")

    copy = git_repo.tester_copy()
    files = sorted(str(path.relative_to(copy.root)) for path in copy.root.rglob("*") if path.is_file())
    copy.remove()

    assert files == [".mainline/features/04be01c9.feature", "features/step_definitions/shop_steps.rb",
                     "test/dsl/shop_dsl.rb", "test/test_helper.rb"]


def test_what_the_tester_may_read_is_set_in_the_tests_section(repo):
    (repo / ".mainline.toml").write_text(CONFIG + 'tester_may_read = ["test", "built.txt"]\n')
    git_repo = with_source(repo)

    copy = git_repo.tester_copy()
    there = (copy.root / "built.txt").exists(), (copy.root / "features").exists(), (copy.root / "lib").exists()
    copy.remove()

    assert there == (True, False, False)


def test_the_testers_changes_come_back_only_in_the_test_folders(repo):
    git_repo = with_source(repo)
    git_repo.place_feature({"id": "04be01c9-d99e"}, "Feature: from Mainline\n")
    copy = git_repo.tester_copy()
    (copy.root / "test" / "dsl" / "shop_dsl.rb").write_text("module ShopDSL\n  def pay; end\nend\n")
    (copy.root / "test" / "dsl" / "refund_dsl.rb").write_text("module RefundDSL\nend\n")
    (copy.root / "lib").mkdir()
    (copy.root / "lib" / "checkout.rb").write_text("class Checkout; def pay; end; end\n")
    (copy.root / ".mainline" / "features" / "04be01c9.feature").write_text("Feature: rewritten\n")

    left_out = git_repo.copy_back(copy)
    copy.remove()

    assert "def pay" in (repo / "test" / "dsl" / "shop_dsl.rb").read_text()
    assert (repo / "test" / "dsl" / "refund_dsl.rb").exists()
    assert (repo / "lib" / "checkout.rb").read_text() == "class Checkout; end\n"
    assert (repo / ".mainline" / "features" / "04be01c9.feature").read_text() == "Feature: from Mainline\n"
    assert left_out == [".mainline/features/04be01c9.feature", "lib/checkout.rb"]


def test_tests_run_in_the_real_repo_and_say_everything(repo):
    (repo / ".mainline.toml").write_text(CONFIG.replace(
        'run_one = "grep -q {scenario} built.txt"', 'run_one = "echo running {scenario}; grep -q {scenario} built.txt"'))
    git_repo = with_source(repo)

    passed, said = git_repo.run_one("Pay by card")

    assert (passed, said.strip()) == (False, "running Pay by card")
