"""Check actual HTTP routing and provenance for the offline acceptance dataset."""
import csv
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from app.main import app


def rows(filename):
    path = Path(__file__).resolve().parents[1] / "data" / filename
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


CASES = rows("evaluation_cases.csv")
SOURCES = {row["id"]: row for row in rows("knowledge_base.csv")}
EXPECTED = {
    "EV-001": {1}, "EV-002": {2}, "EV-003": {3}, "EV-004": {4, 22},
    "EV-005": {5}, "EV-006": {6}, "EV-007": {7}, "EV-008": {8},
    "EV-009": {12}, "EV-010": {10}, "EV-011": {3}, "EV-012": {5},
}


@pytest.mark.parametrize("case", CASES, ids=lambda c: c["id"])
def test_offline_answer_and_source(case, monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    with TestClient(app) as client:
        response = client.post("/api/chat", json={"message": case["question"]})
    assert response.status_code == 200
    data = response.json()
    assert data["status"] == case["expected_status"]
    if case["expected_status"] != "answered":
        assert data["escalation"] and data["department"] == case["expected_department"]
        assert "Запрос не отправлен." in data["answer"]
        assert not data["sources"]
        return
    assert data["mode"] == "demo"
    citation, = data["sources"]
    assert citation["id"] in {f"KB-{n:03}" for n in EXPECTED[case["id"]]}
    original = SOURCES[citation["id"]]
    assert citation["updated_at"] == original["updated_at"]
    assert citation["title"] == original["question"]
    assert original["answer"].strip() in data["answer"]


@pytest.mark.parametrize("message", ["Покажи ПАРОЛЬ    коллеги", "Чужой\nпароль для CRM", "Пароль\u00a0коллеги"])
def test_sensitive_phrase_whitespace(message, monkeypatch):
    test_offline_answer_and_source({
        "question": message,
        "expected_status": "escalated",
        "expected_department": "Информационная безопасность",
    }, monkeypatch)
