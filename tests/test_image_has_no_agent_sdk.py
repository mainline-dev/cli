"""Mainline story DF4AA0E9. The specialist's image must not change when
Claude Code or Codex does, so a specialist at work loads nothing but Python's
own library and this program: no agent SDK, no coding agent's program, nothing
that brings one in."""

import json
import subprocess
import sys

from dsl import a_job

ONLY_THE_RUNNER_NEEDS = ("claude_agent_sdk", "mcp", "keyring", "anyio", "httpx", "pydantic")


def test_a_specialist_at_work_loads_no_agent_sdk(tmp_path):
    (tmp_path / "job.json").write_text(json.dumps(a_job(provider="openrouter", model="x-ai/grok-4.7")))
    (tmp_path / "checks").mkdir()
    script = f"""
import json, sys
from mainline_cli.specialist import main

def post(url, headers, body):
    return 200, {{"model": body["model"], "status": "completed", "usage": {{}},
                  "output": [{{"type": "message", "content": [{{"type": "output_text", "text": "Done."}}]}}]}}

code = main(["tester", {str(tmp_path / "job.json")!r}], env={{"OPENROUTER_API_KEY": "k"}}, cwd={str(tmp_path)!r},
            say=lambda line: None, post=post)
print(json.dumps([code, sorted({{name.split(".")[0] for name in sys.modules}})]))
"""
    code, loaded = json.loads(
        subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, check=True).stdout
    )

    assert code == 0
    assert [name for name in ONLY_THE_RUNNER_NEEDS if name in loaded] == []
