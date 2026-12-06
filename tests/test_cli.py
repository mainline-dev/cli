"""The mainline command."""

import subprocess

from mainline_cli.cli import main

CONFIG = """
trunk = "master"

[tests]
run_one = "grep -q {scenario} built.txt"
run_all = "true"
"""


def run(argv, env, cwd):
    said = []
    code = main(argv, env=env, cwd=str(cwd), say=said.append)
    return code, "\n".join(said)


def git_repo(path):
    subprocess.run(["git", "init", "-q", "-b", "master"], cwd=path, check=True)
    (path / ".mainline.toml").write_text(CONFIG)
    (path / "built.txt").write_text("Pay by card\n")


def test_run_needs_an_api_key_in_the_environment(tmp_path):
    code, said = run(["run"], env={}, cwd=tmp_path)

    assert code == 2
    assert "ANTHROPIC_API_KEY" in said


def test_the_api_key_is_never_said(tmp_path):
    code, said = run(["run"], env={"ANTHROPIC_API_KEY": "sk-ant-secret-123"}, cwd=tmp_path)

    assert code == 2
    assert ".mainline.toml" in said
    assert "sk-ant-secret-123" not in said


def test_check_red_passes_only_while_a_scenario_fails(tmp_path):
    git_repo(tmp_path)

    assert run(["check-red", "04be01c9-d99e", "Pay by invoice"], env={}, cwd=tmp_path)[0] == 0
    assert run(["check-red", "04be01c9-d99e", "Pay by card"], env={}, cwd=tmp_path)[0] == 1


class RefusedSignIn:
    """A sign-in the person denies in the browser, which reaches the CLI as
    the MCP client raises it: inside an exception group."""

    def __init__(self, server_url, say):
        from mainline_cli.sign_in import KeychainStorage

        self.storage = KeychainStorage(server_url)

    def connect(self):
        from mainline_cli.sign_in import SignInRefused

        raise BaseExceptionGroup("unhandled errors in a TaskGroup", [SignInRefused("access_denied")])

    def close(self):
        pass


def test_a_denied_sign_in_is_one_plain_line(tmp_path):
    said = []
    code = main(["login"], env={}, cwd=str(tmp_path), say=said.append, sign_in=RefusedSignIn)

    assert code == 1
    assert len(said) == 1
    assert "access_denied" in said[0]
