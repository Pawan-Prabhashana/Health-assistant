#!/usr/bin/env python3
"""Check a running local stack from the outside, the way a browser would use it.

    python3 scripts/smoke.py [http://localhost:8080]

Needs only the Python standard library. Exits 1 if any check fails.
"""

from __future__ import annotations

import json
import random
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable
from http.cookiejar import CookieJar
from typing import Any

BASE = sys.argv[1].rstrip("/") if len(sys.argv) > 1 else "http://localhost:8080"
DEMO_PATIENT = "0771234567"


class Browser:
    """One visitor with their own cookies."""

    def __init__(self) -> None:
        self._opener = urllib.request.build_opener(
            urllib.request.HTTPCookieProcessor(CookieJar()), urllib.request.ProxyHandler({})
        )

    def open(self, method: str, path: str, body: Any = None) -> Any:
        data = json.dumps(body).encode() if body is not None else None
        request = urllib.request.Request(BASE + path, data, method=method)
        request.add_header("Content-Type", "application/json")
        return self._opener.open(request, timeout=90)

    def call(self, method: str, path: str, body: Any = None) -> tuple[int, Any]:
        try:
            with self.open(method, "/api" + path, body) as response:
                raw = response.read()
                return response.status, json.loads(raw) if raw else None
        except urllib.error.HTTPError as error:
            raw = error.read()
            try:
                return error.code, json.loads(raw)
            except ValueError:
                return error.code, None

    def sign_in(self, phone: str) -> dict[str, Any]:
        status, sent = self.call("POST", "/auth/code", {"phone": phone})
        assert status == 202, f"sign-in code returned {status}: {sent}"
        status, patient = self.call(
            "POST", "/auth/verify", {"phone": phone, "code": sent["demo_code"]}
        )
        assert status == 200, f"sign-in returned {status}"
        return patient

    def ask(self, message: str) -> dict[str, Any]:
        status, thread = self.call("POST", "/sessions", {})
        assert status == 201, f"new conversation returned {status}: {thread}"
        status, reply = self.call(
            "POST", "/chat", {"session_id": thread["id"], "message": message}
        )
        assert status == 200, f"chat returned {status}: {reply}"
        return reply | {"session_id": thread["id"]}


def guest() -> Browser:
    browser = Browser()
    assert browser.call("POST", "/auth/guest")[0] == 204
    return browser


def page_and_readiness() -> str:
    with Browser().open("GET", "/") as page:
        assert b'id="root"' in page.read()
        assert "default-src 'self'" in page.headers["Content-Security-Policy"]
    status, ready = Browser().call("GET", "/health/ready")
    assert status == 200, ready
    return f"assistant mode: {Browser().call('GET', '/config')[1]['assistant_mode']}"


def handbook_answer() -> str:
    reply = guest().ask("What are the visiting hours?")
    assert "11:00" in reply["answer"], reply["answer"]
    assert reply["citations"], "no source shown"
    return reply["citations"][0]


def repeated_question_uses_the_cache() -> str:
    question = "When does the pharmacy open?"
    first = guest().ask(question)
    # The answer is stored just after it is sent, so allow a slow machine some time.
    for _ in range(10):
        time.sleep(0.5)
        second = guest().ask(question)
        if second["verdict"] == "cache_hit":
            break
    assert second["verdict"] == "cache_hit", second["verdict"]
    assert second["citations"] == first["citations"]
    return f"{first['latency_ms']:.0f} ms, then {second['latency_ms']:.0f} ms"


def general_question_is_refused() -> str:
    reply = guest().ask("Who is the president of the USA?")
    assert reply["verdict"] == "out_of_scope", reply
    return reply["answer"]


def emergency_gives_the_ambulance_number() -> str:
    reply = guest().ask("My father has chest pain and can't breathe")
    assert reply["verdict"] == "emergency"
    assert "1990" in reply["answer"]
    return f"{reply['latency_ms']:.0f} ms"


def patient_sees_their_appointment() -> str:
    patient = Browser()
    patient.sign_in(DEMO_PATIENT)
    reply = patient.ask("Do I have an appointment today?")
    assert reply["structured"]["rows"][0][1] == "John Doe"
    return reply["answer"]


def guest_is_asked_to_sign_in() -> str:
    reply = guest().ask("Do I have an appointment today?")
    assert reply["structured"] is None
    assert "sign in" in reply["answer"].lower()
    return ""


def reply_streams_word_by_word() -> str:
    browser = guest()
    _, thread = browser.call("POST", "/sessions", {})
    # A question with a name in it is never cached, so this streams on every run.
    message = "My name is Alex. What happens at discharge?"
    body = {"session_id": thread["id"], "message": message}
    events, arrivals = [], []
    with browser.open("POST", "/api/chat/stream", body) as response:
        for line in response:
            if line.startswith(b"event: "):
                events.append(line[7:].strip().decode())
                arrivals.append(time.monotonic())
    assert events[0] == "routing", events
    assert events[-1] == "final", events
    assert events.count("delta") >= 2, events
    spread = arrivals[-1] - arrivals[0]
    assert spread > 0.05, "the reply arrived in one piece, so a proxy is buffering"
    return f"{events.count('delta')} pieces over {spread:.1f} s"


def strangers_get_nothing() -> str:
    stranger = Browser()
    for path in ("/patients/me", "/patients/me/appointments", "/sessions"):
        assert stranger.call("GET", path)[0] == 401, path
    status, _ = stranger.call("GET", f"/patients/by-phone?phone={DEMO_PATIENT}")
    assert status in (404, 405)
    assert stranger.call("GET", "/metrics")[0] == 404
    return ""


def conversations_are_private() -> str:
    owner, intruder = guest(), guest()
    thread = owner.ask("Is there parking?")["session_id"]
    assert owner.call("GET", f"/chat/history?session_id={thread}")[0] == 200
    assert intruder.call("GET", f"/chat/history?session_id={thread}")[0] == 404
    assert intruder.call("DELETE", f"/sessions/{thread}")[0] == 404
    return ""


def erasing_an_account_ends_it() -> str:
    patient = Browser()
    patient.sign_in(f"078{random.randint(0, 9_999_999):07d}")
    assert patient.call("DELETE", "/patients/me")[0] == 204
    assert patient.call("GET", "/patients/me")[0] == 401
    return ""


CHECKS: list[Callable[[], str]] = [
    page_and_readiness,
    handbook_answer,
    repeated_question_uses_the_cache,
    general_question_is_refused,
    emergency_gives_the_ambulance_number,
    patient_sees_their_appointment,
    guest_is_asked_to_sign_in,
    reply_streams_word_by_word,
    strangers_get_nothing,
    conversations_are_private,
    erasing_an_account_ends_it,
]


def main() -> int:
    failed = 0
    for check in CHECKS:
        name = check.__name__.replace("_", " ")
        try:
            detail = check()
        except Exception as error:
            failed += 1
            print(f"FAIL  {name}: {error or type(error).__name__}")
        else:
            print(f"ok    {name}{f'  ({detail})' if detail else ''}")
    print(f"\n{len(CHECKS) - failed} of {len(CHECKS)} checks passed")
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
