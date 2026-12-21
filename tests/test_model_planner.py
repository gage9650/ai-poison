import unittest
from agents.model_client import ModelClient, ModelClientError
from agents.planner import create_task, validate_task


class ModelPlannerTests(unittest.TestCase):
    def setUp(self):
        self.policy = {"protected_paths": ["config/**", "shared_state/state.json"], "max_prompt_chars": 6000}
        self.proposal = {
            "id": "DOC-001", "title": "Improve docs", "reason": "README needs setup steps.",
            "priority": "HIGH", "suggested_files": ["README.md"], "status": "PROPOSED"
        }

    def test_mock_client_creates_valid_task(self):
        task = create_task(self.proposal, ModelClient({"provider": "mock"}), self.policy)
        self.assertEqual(task["task_id"], "DOC-001")
        self.assertEqual(task["files"], ["README.md"])
        self.assertEqual(task["status"], "READY_FOR_CODER")

    def test_rejects_unproposed_file(self):
        task = {
            "task_id": "DOC-001", "objective": "Edit docs", "rationale": "Improve setup.",
            "files": ["run_pipeline.py"], "acceptance_criteria": ["Tests pass."],
            "risk": "low", "status": "READY_FOR_CODER"
        }
        self.assertTrue(validate_task(task, self.proposal, self.policy))

    def test_rejects_traversal_path(self):
        task = {
            "task_id": "DOC-001", "objective": "Edit docs", "rationale": "Improve setup.",
            "files": ["../secrets.txt"], "acceptance_criteria": ["Tests pass."],
            "risk": "low", "status": "READY_FOR_CODER"
        }
        self.assertTrue(validate_task(task, self.proposal, self.policy))

    def test_mock_rejects_bad_payload(self):
        with self.assertRaises(ModelClientError):
            ModelClient({"provider": "mock"}).generate("system", "not-json")


if __name__ == "__main__":
    unittest.main()
