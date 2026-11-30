import os
import sys
import json
import sqlite3
import jwt
import io
import unittest

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from backend.app import app
from backend.database import get_db_connection, init_db

class TestCourseSystem(unittest.TestCase):
    def setUp(self):
        init_db()
        self.client = app.test_client()
        self.admin_token = jwt.encode(
            {"user_id": 1, "email": "admin@dedcode.ai", "role": "ADMIN"},
            app.config["SECRET_KEY"], algorithm="HS256"
        )
        self.student_token = jwt.encode(
            {"user_id": 2, "email": "yogesh@dedcode.ai", "role": "STUDENT"},
            app.config["SECRET_KEY"], algorithm="HS256"
        )
        self.admin_headers = {"Authorization": f"Bearer {self.admin_token}"}
        self.student_headers = {"Authorization": f"Bearer {self.student_token}"}

    def test_01_admin_role_enforcement(self):
        # Non-admin or student calling admin endpoint must be rejected
        res = self.client.get("/api/admin/courses", headers=self.student_headers)
        self.assertEqual(res.status_code, 401)

        res = self.client.get("/api/admin/settings", headers=self.student_headers)
        self.assertEqual(res.status_code, 401)

        res = self.client.get("/api/admin/courses", headers=self.admin_headers)
        self.assertEqual(res.status_code, 200)

    def test_02_course_crud_and_settings(self):
        # 1. Update settings
        res = self.client.put("/api/admin/settings", headers=self.admin_headers, json={
            "module_credit_reward": 5,
            "default_passing_score": 75,
            "video_watch_threshold_pct": 85
        })
        self.assertEqual(res.status_code, 200)

        # 2. Get settings
        res = self.client.get("/api/admin/settings", headers=self.admin_headers)
        self.assertEqual(res.status_code, 200)
        data = res.get_json()["settings"]
        self.assertEqual(data["module_credit_reward"]["value"], "5")

        # 3. Create Course
        c_payload = {
            "title": "Quantum AI Systems",
            "slug": "quantum-ai-systems",
            "description": "Comprehensive Quantum Computing and AI",
            "category": "Artificial Intelligence",
            "difficulty": "Advanced",
            "duration": "10 Weeks",
            "price_inr": 4500,
            "instructor_name": "Dr. Sarah Lin",
            "learning_style": "Visual & Interactive",
            "skills_covered": ["Qiskit", "Quantum Circuits", "Quantum ML"],
            "career_paths": ["Quantum AI Researcher", "AI Scientist"],
            "status": "DRAFT"
        }
        res = self.client.post("/api/admin/courses", headers=self.admin_headers, json=c_payload)
        self.assertEqual(res.status_code, 201)
        course_id = res.get_json()["course"]["id"]

        # 4. Duplicate Course
        res = self.client.post(f"/api/admin/courses/{course_id}/duplicate", headers=self.admin_headers)
        self.assertEqual(res.status_code, 201)
        dup_course = res.get_json()["course"]
        self.assertIn("Copy", dup_course["title"])

    def test_03_content_items_and_assessment_builder(self):
        # Create a module in an existing course
        res = self.client.get("/api/admin/courses", headers=self.admin_headers)
        courses = res.get_json()["courses"]
        course_id = courses[0]["id"]

        import uuid
        unique_slug = f"m99-adv-trans-{uuid.uuid4().hex[:6]}"
        res = self.client.post(f"/api/admin/courses/{course_id}/modules", headers=self.admin_headers, json={
            "title": "Module 99 - Advanced Transformers",
            "slug": unique_slug,
            "description": "Deep dive into self-attention"
        })
        self.assertEqual(res.status_code, 201)
        module_id = res.get_json()["module_id"]

        # Add Content Items
        res = self.client.post(f"/api/admin/modules/{module_id}/content-items", headers=self.admin_headers, json={
            "item_type": "TEXT",
            "title": "Transformer Architecture Explained",
            "content_data": {"markdown": "# Transformers\nSelf-attention is key."},
            "order_index": 1
        })
        self.assertEqual(res.status_code, 201)
        ci_id = res.get_json()["content_item"]["id"]

        res = self.client.post(f"/api/admin/modules/{module_id}/content-items", headers=self.admin_headers, json={
            "item_type": "CODE",
            "title": "PyTorch Self Attention Snippet",
            "content_data": {"code": "import torch\nimport torch.nn as nn", "language": "python"},
            "order_index": 2
        })
        self.assertEqual(res.status_code, 201)

        # Get Content Items
        res = self.client.get(f"/api/admin/modules/{module_id}/content-items", headers=self.admin_headers)
        self.assertEqual(res.status_code, 200)
        items = res.get_json()["content_items"]
        self.assertGreaterEqual(len(items), 2)

        # Save Assessment Questions
        questions = [
            {
                "id": 1,
                "question": "What is the primary mechanism of Transformers?",
                "type": "mcq",
                "options": ["Recurrence", "Self-Attention", "Convolution", "Genetic Algorithm"],
                "answer": "Self-Attention",
                "explanation": "Transformers rely entirely on self-attention mechanisms to compute representations."
            },
            {
                "id": 2,
                "question": "Transformers process sequences sequentially one by one.",
                "type": "true_false",
                "options": ["True", "False"],
                "answer": "False",
                "explanation": "Transformers process tokens in parallel using positional encodings."
            }
        ]
        res = self.client.post(f"/api/admin/modules/{module_id}/assessment", headers=self.admin_headers, json={"questions": questions})
        self.assertEqual(res.status_code, 200)

        # Verify Admin can see questions with answers
        res = self.client.get(f"/api/admin/modules/{module_id}/assessment", headers=self.admin_headers)
        self.assertEqual(res.status_code, 200)
        adm_q = res.get_json()["questions"]
        self.assertEqual(adm_q[0]["answer"], "Self-Attention")

    def test_04_file_upload_security(self):
        # 1. Executable file blocked
        data = {
            'file': (io.BytesIO(b'#!/bin/bash\necho hack'), 'exploit.sh')
        }
        res = self.client.post('/api/admin/upload', headers=self.admin_headers, data=data, content_type='multipart/form-data')
        self.assertEqual(res.status_code, 400)
        self.assertIn("strictly prohibited", res.get_json()["error"])

        # 2. Python file blocked
        data = {
            'file': (io.BytesIO(b'import os; os.system("rm -rf /")'), 'test.py')
        }
        res = self.client.post('/api/admin/upload', headers=self.admin_headers, data=data, content_type='multipart/form-data')
        self.assertEqual(res.status_code, 400)

        # 3. Valid PDF uploaded
        data = {
            'file': (io.BytesIO(b'%PDF-1.4 Fake PDF Content'), 'curriculum_guide.pdf')
        }
        res = self.client.post('/api/admin/upload', headers=self.admin_headers, data=data, content_type='multipart/form-data')
        self.assertEqual(res.status_code, 201)
        self.assertTrue(res.get_json()["file_url"].endswith(".pdf"))

    def test_05_student_quiz_and_preview_mode(self):
        # Reset system settings reward to 3
        self.client.put("/api/admin/settings", headers=self.admin_headers, json={"module_credit_reward": 3, "default_passing_score": 70})

        # Fetch module as student -> answers must be stripped
        res = self.client.get("/api/courses/applied-machine-learning/modules/m01", headers=self.student_headers)
        self.assertEqual(res.status_code, 200)
        m_data = res.get_json()
        for q in m_data["questions"]:
            self.assertNotIn("answer", q)
            self.assertNotIn("explanation", q)

        # Submit Assessment as student (passing)
        res = self.client.post("/api/modules/m01/submit-assessment", headers=self.student_headers, json={
            "answers": {
                "1": "Contiguous C-style memory allocation",
                "2": "A zero-copy view of memory",
                "3": "dtype="
            }
        })
        self.assertEqual(res.status_code, 200)
        result = res.get_json()
        self.assertTrue(result["passed"])
        self.assertIn("results", result)
        # Results now include explanation
        self.assertIn("explanation", result["results"][0])

        # Admin Preview Mode: should not record progress
        res = self.client.post("/api/modules/m01/submit-assessment?preview=true", headers=self.admin_headers, json={
            "answers": {
                "1": "Contiguous C-style memory allocation",
                "2": "A zero-copy view of memory",
                "3": "dtype="
            }
        })
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.get_json().get("preview_mode"))
        self.assertEqual(res.get_json()["credits_awarded"], 0)

if __name__ == "__main__":
    unittest.main()
