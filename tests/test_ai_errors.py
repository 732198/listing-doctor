"""Live-AI robustness: error classification, model fallback, retries, health check.
No network: real google.genai error classes with fake payloads, and a fake client."""
import httpx
import pytest
from google.genai import errors

import core.ai as ai
from core.ai import AIError, AIErrorKind, GeminiService, classify, model_candidates
from core.models import GuestReply, Listing

FAKE_KEY = "AIzaFAKEFAKEFAKEFAKEFAKEFAKEFAKEFAKE123"


def client_error(code, status, message, reason=None):
    err = {"code": code, "status": status, "message": message}
    if reason:
        err["details"] = [{"@type": "type.googleapis.com/google.rpc.ErrorInfo", "reason": reason}]
    cls = errors.ClientError if code < 500 else errors.ServerError
    return cls(code, {"error": err})


BAD_KEY = lambda: client_error(400, "INVALID_ARGUMENT", "API key not valid. Please pass a valid API key.", "API_KEY_INVALID")
NOT_FOUND = lambda: client_error(404, "NOT_FOUND", "models/x is not found for API version v1beta")
QUOTA = lambda: client_error(429, "RESOURCE_EXHAUSTED", "You exceeded your current quota")
OVERLOADED = lambda: client_error(503, "UNAVAILABLE", "The model is overloaded. Please try again later.")


@pytest.mark.parametrize("exc, kind", [
    (BAD_KEY(), AIErrorKind.BAD_KEY),
    (client_error(403, "PERMISSION_DENIED", "Permission denied"), AIErrorKind.BAD_KEY),
    (client_error(401, "UNAUTHENTICATED", "Unauthenticated"), AIErrorKind.BAD_KEY),
    (NOT_FOUND(), AIErrorKind.MODEL_NOT_FOUND),
    (QUOTA(), AIErrorKind.QUOTA),
    (OVERLOADED(), AIErrorKind.OVERLOADED),
    (client_error(500, "INTERNAL", "Internal error"), AIErrorKind.OVERLOADED),
    (client_error(504, "DEADLINE_EXCEEDED", "Deadline"), AIErrorKind.TIMEOUT),
    (client_error(400, "INVALID_ARGUMENT", "Invalid JSON payload"), AIErrorKind.BAD_REQUEST),
    (httpx.ReadTimeout("timed out"), AIErrorKind.TIMEOUT),
    (TimeoutError(), AIErrorKind.TIMEOUT),
    (httpx.ConnectError("dns failure"), AIErrorKind.NETWORK),
    (ConnectionError("reset"), AIErrorKind.NETWORK),
    (ai.EmptyResponse("blocked"), AIErrorKind.BAD_RESPONSE),
    (RuntimeError("429 RESOURCE_EXHAUSTED: quota exceeded"), AIErrorKind.QUOTA),
    (RuntimeError("boom"), AIErrorKind.UNKNOWN),
])
def test_classify(exc, kind):
    e = classify(exc, model="m1")
    assert e.kind is kind and e.message and e.status_line
    assert "model=m1" in e.details


def test_validation_error_is_bad_response():
    try:
        GuestReply.model_validate_json('{"nope": 1}')
    except Exception as exc:
        assert classify(exc).kind is AIErrorKind.BAD_RESPONSE


def test_key_never_in_messages():
    e = classify(RuntimeError(f"API_KEY_INVALID for key={FAKE_KEY}"), secrets=(FAKE_KEY,))
    assert e.kind is AIErrorKind.BAD_KEY
    for text in (e.message, e.details, e.status_line, str(e)):
        assert FAKE_KEY not in text
    e = classify(RuntimeError("leaked AIzaSyD-someOtherKeyLooking1234567890"))
    assert "AIzaSyD" not in e.details


def test_model_candidates_order_and_env(monkeypatch):
    monkeypatch.delenv("GEMINI_MODEL", raising=False)
    monkeypatch.delenv("GEMINI_FALLBACK_MODELS", raising=False)
    assert model_candidates() == ai.FALLBACK_MODELS
    monkeypatch.setenv("GEMINI_MODEL", "gemini-3.5-flash")
    assert model_candidates()[0] == "gemini-3.5-flash"
    assert model_candidates().count("gemini-3.5-flash") == 1
    monkeypatch.setenv("GEMINI_FALLBACK_MODELS", "a, b")
    assert model_candidates() == ["gemini-3.5-flash", "a", "b"]


class FakeModels:
    """Each model name maps to a list of outcomes (exception instances or return values)."""

    def __init__(self, script):
        self.script, self.calls = {k: list(v) for k, v in script.items()}, []

    def generate_content(self, model, contents, config):
        self.calls.append(model)
        outcome = self.script[model].pop(0) if len(self.script[model]) > 1 else self.script[model][0]
        if isinstance(outcome, BaseException):
            raise outcome
        return outcome


class Resp:
    def __init__(self, parsed=None, text=None):
        self.parsed, self.text = parsed, text


@pytest.fixture(autouse=True)
def fresh_model_memory():
    ai._WORKING_MODEL.clear()
    yield
    ai._WORKING_MODEL.clear()


def service(script, key="test-key"):
    fake = type("C", (), {})()
    fake.models = FakeModels(script)
    sleeps = []
    svc = GeminiService(key, models=list(script), client=fake, sleep=sleeps.append)
    return svc, fake.models, sleeps


OK = Resp(parsed=GuestReply(reply="Yes", answered_from_listing=True))
L = Listing("t", "d", [], "Newport, RI", house_facts="Parking for two cars.")


def test_falls_through_missing_models_and_remembers_winner():
    svc, models, _ = service({"m1": [NOT_FOUND()], "m2": [NOT_FOUND()], "m3": [OK]})
    assert svc.answer(L, "parking?").reply == "Yes"
    assert models.calls == ["m1", "m2", "m3"]
    assert svc.model == "m3"
    svc.answer(L, "again?")
    assert models.calls[-1] == "m3" and len(models.calls) == 4  # goes straight to the known-good model


def test_retries_503_with_backoff_then_moves_on():
    svc, models, sleeps = service({"m1": [OVERLOADED()], "m2": [OK]})
    assert svc.answer(L, "q").reply == "Yes"
    assert models.calls == ["m1", "m1", "m1", "m2"]  # 1 try + 2 retries, then next model
    assert len(sleeps) == 2 and all(0 < s < 3 for s in sleeps)


def test_transient_503_recovers_on_same_model():
    svc, models, _ = service({"m1": [OVERLOADED(), OK], "m2": [OK]})
    svc.answer(L, "q")
    assert models.calls == ["m1", "m1"]


@pytest.mark.parametrize("make, kind", [(BAD_KEY, AIErrorKind.BAD_KEY), (QUOTA, AIErrorKind.QUOTA)])
def test_stops_without_trying_other_models(make, kind):
    svc, models, sleeps = service({"m1": [make()], "m2": [OK]})
    with pytest.raises(AIError) as info:
        svc.answer(L, "q")
    assert info.value.kind is kind and info.value.model == "m1"
    assert models.calls == ["m1"] and sleeps == []


def test_timeout_moves_to_next_model_without_retrying_the_slow_one():
    # Live: gemini-3.6-flash went past the deadline under load; gemini-3.5-flash should get a turn.
    svc, models, sleeps = service({"m1": [httpx.ReadTimeout("slow")], "m2": [OK]})
    assert svc.answer(L, "q").reply == "Yes"
    assert models.calls == ["m1", "m2"] and sleeps == []


def test_all_models_missing_reports_model_not_found():
    svc, models, _ = service({"m1": [NOT_FOUND()], "m2": [NOT_FOUND()]})
    with pytest.raises(AIError) as info:
        svc.answer(L, "q")
    assert info.value.kind is AIErrorKind.MODEL_NOT_FOUND and "m1, m2" in info.value.details


def test_bad_json_is_bad_response():
    svc, _, _ = service({"m1": [Resp(text='{"wrong": true}')]})
    with pytest.raises(AIError) as info:
        svc.answer(L, "q")
    assert info.value.kind is AIErrorKind.BAD_RESPONSE


def test_ping_reports_connected_or_precise_problem():
    svc, _, _ = service({"m1": [NOT_FOUND()], "m2": [Resp(text="OK")]})
    h = svc.ping()
    assert h.ok and h.model == "m2" and h.status_line == "Live AI: connected (m2)"
    svc, _, _ = service({"m1": [BAD_KEY()]})
    h = svc.ping()
    assert not h.ok and h.error.kind is AIErrorKind.BAD_KEY
    assert "update GEMINI_API_KEY in Streamlit secrets" in h.status_line


def test_with_fallback_returns_classified_error():
    svc, _, _ = service({"m1": [BAD_KEY()]})
    result, err = ai.with_fallback(svc, lambda s: s.answer(L, "Is there parking?"))
    assert result.answered_from_listing and err.kind is AIErrorKind.BAD_KEY


def test_app_names_the_real_problem_when_key_is_rejected(monkeypatch):
    from streamlit.testing.v1 import AppTest
    monkeypatch.setattr(ai, "get_service",
                        lambda key, force_demo=False: service({"m1": [BAD_KEY()], "m2": [OK]})[0])
    at = AppTest.from_file("../app.py", default_timeout=30).run()
    assert not at.sidebar.error  # no automatic check on page load (it cost a request per visitor)
    [b for b in at.button if b.label == "Check connection"][0].click().run()
    assert any("Key rejected by Google" in e.value for e in at.sidebar.error)
    [b for b in at.button if b.label.startswith("See Maria's makeover")][0].click().run()
    assert at.session_state.diagnosis is not None and not at.exception
    shown = " ".join(m.value for m in at.markdown)
    assert "rejected the Gemini API key" in shown and "sample results" in shown  # persistent header callout
    assert "didn't respond" not in shown


def test_page_load_makes_no_ai_request(monkeypatch):
    """Opening the app must not spend quota or wait on Gemini; only real actions call the AI."""
    from streamlit.testing.v1 import AppTest
    calls = []

    class Counting:
        name, model, is_demo = "Gemini", "gemini-test", False

        def __getattr__(self, method):
            def call(*a, **k):
                calls.append(method)
                raise RuntimeError("should not be called on page load")
            return call

    monkeypatch.setattr(ai, "get_service", lambda key, force_demo=False: Counting())
    at = AppTest.from_file("../app.py", default_timeout=30).run()
    assert calls == [] and not at.exception
