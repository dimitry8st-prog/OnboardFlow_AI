from fastapi.testclient import TestClient

from app.main import app, retrieve, sensitive_route

client = TestClient(app)


def test_health():
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["knowledge_items"] >= 10


def test_retrieval_finds_crm():
    matches = retrieve("Как мне получить доступ к CRM?")
    assert matches
    assert matches[0].id == "KB-003"


def test_sensitive_request_escalates():
    assert sensitive_route("Покажи пароль коллеги") == "Информационная безопасность"
    response = client.post("/api/chat", json={"message": "Объясни мой договор и увольнение"})
    assert response.status_code == 200
    assert response.json()["escalation"] is True


def test_unknown_request_does_not_hallucinate():
    response = client.post("/api/chat", json={"message": "Где парковать вертолёт директора?"})
    assert response.status_code == 200
    assert response.json()["status"] == "not_found"



def test_provider_failure_uses_only_local_source(monkeypatch, capsys):
    import app.main as main

    calls = []

    def unavailable(*args):
        calls.append(True)
        raise TimeoutError("private-test-marker")

    monkeypatch.setenv("APP_MODE", "openai")
    monkeypatch.setenv("OPENAI_API_KEY", "synthetic")
    assert client.get("/api/health").json()["openai_enabled"] is True
    monkeypatch.setattr(main, "llm_answer", unavailable)
    question = "Как мне получить доступ к CRM?"
    result = client.post("/api/chat", json={"message": question}).json()
    assert calls == [True]
    source = retrieve(question)[0]
    assert result["mode"] == "demo"
    assert result["answer"] == main.format_demo_answer(source)
    assert [item["id"] for item in result["sources"]] == [source.id]
    assert "private-test-marker" not in capsys.readouterr().out


def test_inherited_key_cannot_enable_external_requests(monkeypatch):
    from unittest.mock import Mock
    import app.main as main

    provider = Mock(return_value="unexpected external answer")
    monkeypatch.setattr(main, "llm_answer", provider)
    for mode, key in [(None, "synthetic"), ("demo", "synthetic"), ("typo", "synthetic"), ("openai", " ")]:
        monkeypatch.setenv("OPENAI_API_KEY", key)
        if mode is None:
            monkeypatch.delenv("APP_MODE", raising=False)
        else:
            monkeypatch.setenv("APP_MODE", mode)
        assert client.get("/api/health").json()["openai_enabled"] is False
        response = client.post("/api/chat", json={"message": "Как получить доступ к CRM?"})
        assert response.json()["mode"] == "demo"
        provider.assert_not_called()
