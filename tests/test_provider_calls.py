"""The call to a provider itself, made here to a small server on this
machine: what goes out, and what comes back when it goes wrong."""

import http.server
import json
import threading

import pytest

from mainline_cli.providers import post


@pytest.fixture
def server():
    heard = []

    class Answers(http.server.BaseHTTPRequestHandler):
        def do_POST(self):
            heard.append((self.headers, json.loads(self.rfile.read(int(self.headers["content-length"])))))
            status, said = {
                "/fine": (200, b'{"output": []}'),
                "/refuses": (401, b'{"error": {"message": "no"}}'),
                "/broken": (502, b"<html>Bad gateway</html>"),
            }[self.path]
            self.send_response(status)
            self.end_headers()
            self.wfile.write(said)

        def log_message(self, *_):
            pass

    there = http.server.HTTPServer(("127.0.0.1", 0), Answers)
    threading.Thread(target=there.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{there.server_port}", heard
    there.shutdown()
    there.server_close()


def test_the_question_and_the_key_go_out_as_they_are(server):
    address, heard = server

    assert post(f"{address}/fine", {"authorization": "Bearer a-key"}, {"input": "naïve"}) == (200, {"output": []})
    headers, body = heard[0]
    assert (headers["authorization"], headers["content-type"], body) == (
        "Bearer a-key",
        "application/json",
        {"input": "naïve"},
    )


def test_a_refusal_comes_back_with_its_reason(server):
    address, _ = server

    assert post(f"{address}/refuses", {}, {}) == (401, {"error": {"message": "no"}})


def test_an_answer_that_is_not_json_is_still_an_answer(server):
    address, _ = server

    assert post(f"{address}/broken", {}, {}) == (502, {"error": {"message": "<html>Bad gateway</html>"}})


def test_no_answer_at_all_counts_as_busy():
    status, answer = post("http://127.0.0.1:9/", {}, {})

    assert status == 503
    assert "no answer" in answer["error"]["message"]
