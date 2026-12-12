"""Verify role-local configuration and bounded artifact skills."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from agents.base_agent import BaseAgent
from agents.registry import AGENTS
from infrastructure.execution.execution_policy import execute_skill


class AgentSkillsTests(unittest.TestCase):
    def test_agent_loads_enabled_skills_in_yaml_order(self):
        defaults = AGENTS["scan"]
        with TemporaryDirectory() as folder:
            directory = Path(folder)
            (directory / "prompt.md").write_text("Explain local evidence.", encoding="utf-8")
            config = directory / "config.yaml"
            config.write_text("name: Scan\ndescription: Local evidence\nskills: [scan-result-analysis]\n",
                              encoding="utf-8")
            agent = BaseAgent.load(directory / "agent.py", "scan", "service", defaults.skills)
            self.assertEqual(agent.configuration()["prompt"], "Explain local evidence.")
            self.assertEqual([skill.name for skill in agent.skills], ["scan-result-analysis"])
            config.write_text("name: Scan\ndescription: Local evidence\nskills: [unregistered]\n", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "registered names"):
                BaseAgent.load(directory / "agent.py", "scan", "service", defaults.skills)

    def test_linux_socket_listing_retains_host_local_scope(self):
        listing = "State Recv-Q Send-Q Local Address:Port Peer Address:Port\nLISTEN 0 128 [::]:443 [::]:*"
        result = execute_skill(AGENTS["scan"].skills[1], [{"id": "E1", "observation": listing}])["result"]
        self.assertEqual(result["local_sockets"], [{"evidence_id": "E1", "binding": "[::]",
                                                  "port": 443, "local_state": "LISTEN",
                                                  "remote_reachability": "unknown"}])

    def test_linux_os_release_treats_shell_syntax_as_data(self):
        evidence = {"id": "E1", "observation": 'ID=debian\nVERSION_ID="12"\nUNRELATED=$(ignored)'}
        result = execute_skill(AGENTS["vulns"].skills[1], [evidence])["result"]
        self.assertEqual(result["operating_systems"], [{
            "evidence_id": "E1", "reported_os": {"ID": "debian", "VERSION_ID": "12"}
        }])
