"""Tests with a synthetic model transport. No provider credentials or target traffic."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from fastapi.testclient import TestClient
import httpx

from sentinel.api import create_app
from sentinel.evaluation import CORPUS, evaluate_case
from sentinel.knowledge import Knowledge, related_memory


class ModelWorkflowTests(unittest.TestCase):
    def setUp(self):
        temporary = TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        app = create_app(self.root / "mission.db", run_worker=False)
        self.app = app
        self.client = TestClient(app)
        self.path = "/api/missions/" + self.client.post("/api/missions", json={
            "title": "Evidence workflow", "objective": "Compare service inventory and record evidence gaps",
            "model_analysis": True,
        }).json()["id"]
        self.record = dict(source="Operator inventory", asset="192.168.56.10", kind="service",
                           observation="A sanitized inventory entry.", port=443, protocol="tcp",
                           service="https", service_state="open")
        self.entry = self.client.post(self.path + "/evidence", json=self.record).json()
        agent = self.client.get("/api/agents").json()["orchestrator"]
        self.assertEqual(self.client.put("/api/agents/orchestrator", json={
            **agent, "provider": "groq", "model": "test-model", "prompt": "Summarize open questions."
        }).status_code, 200)
        self.client.post(self.path + "/control/start", json={})

    def test_groq_contract_and_actual_analysis(self):
        def reply(url, *, headers, json):
            self.assertEqual(url, "https://api.groq.com/openai/v1/chat/completions")
            self.assertEqual(json["model"], "test-model")
            self.assertNotIn("tools", json)
            self.assertIn("Summarize open questions.", json["messages"][0]["content"])
            self.assertIn(self.entry["id"], json["messages"][1]["content"])
            payload = {"choices":[{"message":{"content": self.reply_text()}}],
                       "usage":{"total_tokens": 61}}
            return httpx.Response(200, json=payload, request=httpx.Request("POST", url))

        with patch.dict("os.environ", {"GROQ_API_KEY": "test-key"}), patch("httpx.Client.post", side_effect=reply):
            self.app.state.step()
        state = self.client.get(self.path).json()
        self.assertEqual(state["decisions"][0]["execution_provider"], "groq")
        self.assertEqual(state["decisions"][0]["model_analysis"]["tokens"]["total_tokens"], 61)
        self.assertEqual(state["decisions"][0]["explanation"], "Only one inventory source supplied.")
        self.assertIn("model_completed", [e["type"] for e in self.client.get(self.path + "/events").json()])

    def reply_text(self, evidence_id=None):
        return json.dumps(dict(conclusion="Service evidence requires corroboration.",
                               explanation="Only one inventory source supplied.",
                               justification="Single source.", limitations="Scope limited to supplied evidence.",
                               evidence_ids=[evidence_id or self.entry["id"]], task_priorities=["T-002"]))

    def test_invented_citation_fails_task_with_no_fallback(self):
        with patch("sentinel.analysis.completion", return_value=(self.reply_text("fabricated"), {})):
            self.app.state.step()
        state = self.client.get(self.path).json()
        self.assertEqual(state["tasks"][0]["status"], "failed")
        self.assertEqual(state["decisions"][0]["model_analysis"]["status"], "failed")

    def test_stop_during_model_request_discards_result(self):
        def reply(*args, **kwargs):
            self.assertEqual(self.client.post(self.path + "/control/stop", json={}).status_code, 200)
            return self.reply_text(), {}
        with patch("sentinel.analysis.completion", side_effect=reply):
            self.app.state.step()
        state = self.client.get(self.path).json()
        self.assertEqual(state["status"], "stopped")
        self.assertFalse(state["decisions"])

    def test_pause_extends_existing_plan_and_records_conflict(self):
        with patch("sentinel.analysis.completion", return_value=(self.reply_text(), {})):
            self.app.state.step()
        self.client.post(self.path + "/control/pause", json={})
        response = self.client.post(self.path + "/evidence", json={
            **self.record, "source": "Second operator", "service_state": "closed"
        })
        self.assertEqual(response.status_code, 201)
        self.client.post(self.path + "/control/resume", json={})
        for _ in range(4):
            self.app.state.step()
        state = self.client.get(self.path).json()
        self.assertEqual(len(state["tasks"]), 4)
        self.assertEqual(state["status"], "completed")
        self.assertTrue(any(item["issue"] == "Conflicting observations"
                            for card in state["decisions"] for item in card["critic_feedback"]))

    def test_source_locators_and_memory_relevance(self):
        (self.root / "reference.txt").write_text("Service inventory verification provenance.", encoding="utf-8")
        index = Knowledge.load(self.root)
        self.assertEqual(index.search("service verification")[0]["locator"], "text, chunk 1")
        self.assertFalse(index.search("unrelated"))
        memory = related_memory({"objective":"inventory", "memory":[
            {"timestamp":"2025-01-01","evidence_ids":["e"],"content":"Earlier source"},
            {"timestamp":"2025-01-02","evidence_ids":[],"content":"Unrelated latest record"},
        ]}, {"description":"review", "evidence_ids":["e"]}, 1)
        self.assertEqual(memory[0]["content"], "Earlier source")

    def test_ablation_verifier_rejects_inconsistent_result(self):
        response = '{"state":"open","evidence_ids":["E1"]}', {"total_tokens": 22}
        with patch("sentinel.evaluation.completion", return_value=response):
            row = evaluate_case(None, CORPUS[1], "verified")
        self.assertTrue(row["rejected"])
        self.assertTrue(row["unsupported_claim"])
        self.assertEqual(row["evidence_completeness"], .5)
        self.assertEqual(row["tokens"], 22)

    def test_finding_validation_requires_separate_source(self):
        key = self.client.post("/api/missions", json={"title":"Validation", "objective":"Review configuration"}).json()["id"]
        path = "/api/missions/" + key
        evidence = dict(source="Configuration log", asset="192.168.56.10", kind="configuration",
                        observation="Sanitized configuration observation.")
        first = self.client.post(path + "/evidence", json=evidence).json()
        second = self.client.post(path + "/evidence", json={
            **evidence, "kind":"impact", "source":"Independent change record"
        }).json()
        self.client.post(path + "/control/start", json={})
        for _ in range(3):
            self.app.state.step()
        finding = self.client.get(path).json()["findings"][0]
        endpoint = path + "/findings/" + finding["id"] + "/validate"
        self.assertEqual(self.client.post(endpoint, json={"evidence_id":first["id"],"reason":"Reviewed"}).status_code,422)
        self.assertEqual(self.client.post(endpoint, json={"evidence_id":second["id"],"reason":"Reviewed"}).status_code,409)
        proposal = self.client.get(path).json()["approvals"][0]
        self.client.post(path + "/approvals/" + proposal["id"], json={"decision":"approved","reason":"Reviewed source"})
        result = self.client.post(endpoint, json={"evidence_id":second["id"],"reason":"Compared records"})
        self.assertEqual(result.json()["verification"], "operator-validated")
