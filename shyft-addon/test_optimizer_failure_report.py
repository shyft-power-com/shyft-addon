"""Kein Optimierungsergebnis: Fehlerbericht an shyft-power mit kurzer Diagnose (ohne Geraete-/Personendaten) und Problem-Karte
fuer den Nutzer mit Verweis auf die Support-Funktion; die Karte verschwindet, sobald wieder ein Ergebnis kommt."""
import json
from datetime import datetime, timezone

import app


def _isolate(monkeypatch, tmp_path):
    monkeypatch.setattr(app.problem_registry, "PROBLEMS_PATH", str(tmp_path / "problems.json"))
    monkeypatch.setattr(app, "DASHBOARD_CACHE_PATH", str(tmp_path / "missing_cache.json"))
    monkeypatch.setattr(app.shyft_adapter, "bubble_token", "prefix|1234567890x111|supersecretvalue")
    monkeypatch.setattr(app, "_optimizer_diag", {"sends": [], "poll": None})
    reports = []

    def fake_log(context, error_type, error_message, **kwargs):
        reports.append((context, error_type, error_message))
        return True

    monkeypatch.setattr(app, "log_error_to_shyft", fake_log)
    return reports


def _send(status, body, attempt=1, period=48):
    app._record_optimizer_send_diag(
        datetime(2026, 12, 3, 20, 55, 1, tzinfo=timezone.utc), period, attempt,
        json.dumps({"status": "success", "external_status": status, "external_body": body}))


def test_report_contains_diagnostics_and_problem_card(monkeypatch, tmp_path):
    reports = _isolate(monkeypatch, tmp_path)
    _send(500, '{"status":"error","message":"Internal"}')
    app._record_optimizer_poll_diag("Antwort ohne Optimierungslauf")
    app._handle_optimizer_wait_exhausted(None, 48, 1)

    context, error_type, message = reports[0]
    assert (context, error_type) == ("optimizer_wait", "optimizer_no_result")
    assert "kein Optimierungsergebnis erhalten" in message
    assert "HTTP 500" in message and "Internal" in message and "optimizer_period=48" in message
    assert "Antwort ohne Optimierungslauf" in message
    assert "Letzte erfolgreiche Optimierung: unbekannt" in message

    problems = app.problem_registry.active_problems()
    texts = [p["message"] for p in problems]
    assert any(t.startswith(app.OPTIMIZER_PROBLEM_MESSAGE) for t in texts)
    text = next(t for t in texts if t.startswith(app.OPTIMIZER_PROBLEM_MESSAGE))
    assert "Fehlerbericht wurde automatisch" in text and "Log senden" in text and "Hilfe-Assistenten" in text


def test_secrets_are_redacted_and_text_is_capped(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    _send(401, 'token=supersecretvalue ' + "x" * 1000)
    text = app._optimizer_diagnostics_text()
    assert "supersecretvalue" not in text
    assert len(text) < 800


def test_send_exception_is_recorded(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    app._record_optimizer_send_diag(datetime(2026, 12, 3, 20, 55, tzinfo=timezone.utc), 48, 1,
                                    json.dumps({"status": "error", "message": "Read timed out"}))
    assert "Fehler: Read timed out" in app._optimizer_diagnostics_text()


def test_only_last_sends_are_kept(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    for attempt in range(1, 6):
        _send(200, "{}", attempt=attempt)
    assert [s["attempt"] for s in app._optimizer_diag["sends"]] == [3, 4, 5]


def test_card_without_report_sentence_when_report_not_sent(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    monkeypatch.setattr(app, "log_error_to_shyft", lambda *a, **k: False)
    app._handle_optimizer_wait_exhausted(None, 48, 1)
    text = app.problem_registry.active_problems()[0]["message"]
    assert "Fehlerbericht" not in text and "Log senden" in text


def test_timeout_exhausted_reports_too(monkeypatch, tmp_path):
    reports = _isolate(monkeypatch, tmp_path)
    app._handle_optimizer_timeout(None, 40, app.MAX_OPTIMIZER_TIMEOUT_RETRIES + 1)
    assert reports[0][1] == "optimizer_timeout_exhausted" and "Diagnose:" in reports[0][2]
    assert app.problem_registry.is_active(app.OPTIMIZER_PROBLEM_ID)


def test_result_clears_the_card(monkeypatch, tmp_path):
    _isolate(monkeypatch, tmp_path)
    app._handle_optimizer_wait_exhausted(None, 48, 1)
    assert app.problem_registry.is_active(app.OPTIMIZER_PROBLEM_ID)
    monkeypatch.setattr(app, "is_demo_mode", lambda: False)
    monkeypatch.setattr(app, "extract_shyft_user_id", lambda token: "1234567890x111")
    monkeypatch.setattr(app, "_clear_pending_optimizer_wait", lambda: None)
    monkeypatch.setattr(app, "_write_dashboard_cache", lambda *a, **k: None)
    monkeypatch.setattr(app.shyft_adapter, "get_input_output_csv", lambda *a, **k: {
        "response": {"optimizer_run": {"input_csv": "a;b", "output_csv": "c;d", "creation_date": 1796331957243, "_id": "x"}}})
    monkeypatch.setattr(app, "_optimizer_run_creation_ms", lambda run: 1796331957243)
    app._check_optimizer_result(datetime.now(timezone.utc), 48, 1, True, [])
    assert not app.problem_registry.is_active(app.OPTIMIZER_PROBLEM_ID)


# --- Senden scheitert: sofort entscheiden statt 10 Minuten zu warten; Netzwerkfehler des Nutzers werden nicht gemeldet ---------------
def test_send_classification():
    assert app._optimizer_send_failure(json.dumps({"external_status": 200})) is None
    assert app._optimizer_send_failure(json.dumps({"external_status": 500})) == "backend"
    assert app._optimizer_send_failure(json.dumps({"external_status": 404})) == "backend"
    assert app._optimizer_send_failure(json.dumps({"status": "error", "message": "x", "network_error": True})) == "network"
    assert app._optimizer_send_failure(json.dumps({"status": "error", "message": "bug", "network_error": False})) == "backend"
    assert app._optimizer_send_failure("kein json") == "backend"


def test_adapter_marks_network_errors():
    import requests
    from shyft_adapter import is_network_error
    assert is_network_error(requests.exceptions.ConnectionError("dns"))
    assert is_network_error(requests.exceptions.ReadTimeout("slow"))
    assert is_network_error(requests.exceptions.SSLError("tls"))
    assert not is_network_error(ValueError("bug"))
    assert not is_network_error(requests.exceptions.HTTPError("500"))


def test_adapter_call_workflow_reports_network_error(monkeypatch):
    import requests
    import shyft_adapter
    adapter = shyft_adapter.ShyftAdapter(bubble_token="prefix|1|secretsecret")

    def boom(*a, **k):
        raise requests.exceptions.ConnectionError("NameResolutionError")

    monkeypatch.setattr(shyft_adapter.requests, "post", boom)
    data = json.loads(adapter._call_workflow("update_site_addon", "{}"))
    assert data["status"] == "error" and data["network_error"] is True


def test_network_send_failure_is_not_reported(monkeypatch, tmp_path):
    reports = _isolate(monkeypatch, tmp_path)
    result = json.dumps({"status": "error", "message": "NameResolutionError", "network_error": True})
    assert app._handle_optimizer_send_failure(result, 48, 1) is True
    assert reports == []
    assert not app.problem_registry.is_active(app.OPTIMIZER_PROBLEM_ID)


def test_backend_send_failure_is_reported_at_once(monkeypatch, tmp_path):
    reports = _isolate(monkeypatch, tmp_path)
    _send(500, "Internal")
    result = json.dumps({"status": "success", "external_status": 500, "external_body": "Internal"})
    assert app._handle_optimizer_send_failure(result, 48, 1) is True
    assert reports[0][1] == "optimizer_send_failed"
    assert "HTTP 500" in reports[0][2] and "Diagnose:" in reports[0][2]
    text = next(p["message"] for p in app.problem_registry.active_problems())
    assert text.startswith(app.OPTIMIZER_SEND_PROBLEM_MESSAGE) and "Log senden" in text


def test_successful_send_is_not_a_failure(monkeypatch, tmp_path):
    reports = _isolate(monkeypatch, tmp_path)
    assert app._handle_optimizer_send_failure(json.dumps({"external_status": 200}), 48, 1) is False
    assert reports == []


def test_only_network_failed_polls_are_not_reported(monkeypatch, tmp_path):
    reports = _isolate(monkeypatch, tmp_path)
    app._record_optimizer_poll_diag("Fehler: ConnectionError", network=True)
    app._record_optimizer_poll_diag("Fehler: ReadTimeout", network=True)
    app._handle_optimizer_wait_exhausted(None, 48, 1)
    assert reports == []
    assert not app.problem_registry.is_active(app.OPTIMIZER_PROBLEM_ID)


def test_mixed_polls_are_reported(monkeypatch, tmp_path):
    reports = _isolate(monkeypatch, tmp_path)
    app._record_optimizer_poll_diag("Fehler: ConnectionError", network=True)
    app._record_optimizer_poll_diag("Antwort ohne Optimierungslauf")
    app._handle_optimizer_wait_exhausted(None, 48, 1)
    assert reports[0][1] == "optimizer_no_result"
