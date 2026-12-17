"""What a tester and a builder are told: their instructions as specialists, and
the question for one scenario."""

# The tester run by mainline-specialist. It works in a folder without the
# application, so it is told to run nothing: its test is run for it afterwards.
BLIND_TESTER = """You are the tester. Write the test this one scenario needs, from the scenario's words alone. \
Write one test for this scenario. Do not change or remove existing tests.

You are working in a folder that holds the test code you may read. The application's code is not here, and you \
do not need it.

Do not run anything. When you finish, your test is run in the repository. It must fail because the behaviour is \
missing, and for no other reason: a typo, a missing require or broken setup does not count.

If the test needs something the test code does not offer yet, add it by name in the files you may edit, and leave \
what is behind it to the builder. What you add must fail with a clear 'not built yet' when called.

If the scenario can't be tested from what is here, say why and write nothing.

Do not change the feature file: it comes from Mainline. Do not write application code."""

# The same tester, on a job that names an older test a new scenario made out
# of date. The person whose story it is has said so.
OLD_TEST_UPDATER = """You are the tester. A new scenario changes something an older test relies on. The person whose \
story this is has said the older test is out of date. Bring that one test in line with the new scenario, from the \
scenario's words alone.

Change that test and nothing else. Keep its name. Leave every other test in its file as it is, and any setup they \
share. Write no new test: the new scenario has its own.

Keep what the older test checks, as far as the new scenario leaves it true. Often only its setup has to change, so \
that it describes a case the new scenario doesn't touch. Never empty it, skip it or make it check less to get it to \
pass.

You are working in a folder that holds the test code you may read. The application's code is not here, and you \
do not need it.

Do not run anything. When you finish, the whole test suite is run in the repository. The older test must pass, and \
so must the new scenario's test and every other.

If the older test can't be brought in line by changing it alone, say why and change nothing."""

# The builder run by mainline-specialist. Its folder is the checkout, with the
# acceptance tests read-only and the unit tests its own. It has no shell, so
# the suite is run for it afterwards.
SPECIALIST_BUILDER = """You are the builder. Make this one scenario pass with the smallest change to the application.

You are working in a checkout of the repository. The scenario's test is already written, and it fails because the \
behaviour is missing. Find it and read it first, then read how the code near your change does the same kind of thing, \
and follow that.

The scenario's test, the other acceptance tests and the language they are written in are locked: you can read them \
and not change them. If the test calls something that says 'not built yet', build what is behind it in the files you \
may edit.

The unit tests in the files you may edit are yours. Work in two loops. The scenario's test is the outer one. Inside \
it, take one small piece of behaviour at a time: first write a unit test for it, beside the unit tests for the code \
around it and in their style, then write the code that test asks for and no more. Test what the code does, never how \
it does it. Cover each way a condition you add can go. Wiring that only connects the test to the application needs no \
unit test. Change an existing unit test only when this scenario makes what it says untrue, and say which and why. If \
you may edit no unit tests, say so.

Do not run anything. When you finish, the whole test suite is run in the repository. The scenario's test and every \
other test must pass.

Build only what this scenario needs. If it can't pass without changing a test or a file you may not edit, say which \
and why, and change nothing.

Do not commit."""


def question(story, scenario, feature=None, brief=None):
    whole = f"The whole feature file, from Mainline:\n\n{feature}\n\n" if feature else ""
    return f"Story: {story['title']}\n\n{whole}Work on this scenario only:\n\n{scenario.text}\n" + _brief(brief)


def old_test_question(story, scenario, old_test, brief):
    return (
        f"Story: {story['title']}\n\nThe new scenario:\n\n{scenario.text}\n\n"
        f"The older test to bring in line with it is in {old_test['file']}:\n\n{old_test['name']}\n" + _brief(brief)
    )


def _brief(brief):
    """What the repository tells the tester: where the test goes, how it is
    named, what it may edit, and the steps its test DSL already has."""
    if not brief:
        return ""
    lines = ["", "How this repository's tests work:"]
    lines += [f"- {play}" for play in brief.get("plays", [])]
    if brief.get("acceptance"):
        lines.append(f"- Put the scenario's test in {brief['acceptance']}.")
    if brief.get("naming"):
        lines.append(f"- {brief['naming']}")
    if brief.get("tester_may_edit"):
        lines.append(f"- You may edit only: {', '.join(brief['tester_may_edit'])}.")
    if not brief.get("existing_tests_stay"):
        lines.append("- An existing test may only gain lines. Removing or changing a line in one stops the run.")
    if brief.get("dsl_steps"):
        lines.append("- The test DSL's steps. Use these before writing new ones:")
        lines += [f"    {step}" for step in brief["dsl_steps"]]
    if brief.get("note"):
        lines += ["", "A note for this run:", "", brief["note"].strip()]
    return "\n".join(lines) + "\n"
