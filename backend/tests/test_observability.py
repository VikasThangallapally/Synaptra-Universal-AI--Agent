from types import SimpleNamespace

from app.core import observability


def test_langsmith_tracer_redacts_inputs_and_outputs(monkeypatch):
    captured = {}

    class FakeClient:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    settings = SimpleNamespace(
        langsmith_tracing=True,
        langsmith_api_key="test-langsmith-key",
        langsmith_endpoint="https://api.smith.langchain.com",
        langsmith_project="universal-ai-agent",
    )
    monkeypatch.setattr(observability, "Client", FakeClient)
    monkeypatch.setattr(observability, "get_settings", lambda: settings)
    observability._get_tracer.cache_clear()
    try:
        callbacks = observability.tracing_callbacks()
    finally:
        observability._get_tracer.cache_clear()

    assert len(callbacks) == 1
    assert captured["hide_inputs"]({"prompt": "private text"}) == {}
    assert captured["hide_outputs"]({"response": "private text"}) == {}
