import sys
import os
import unittest
import json
import io
import jwt
from datetime import datetime, timezone, timedelta

# Ensure root directory is in sys.path
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))

from backend.app import app
from backend.database import get_db_connection, init_db

class TestFullCourseLearningSystem(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        app.config['TESTING'] = True
        cls.client = app.test_client()
        init_db()

        # Generate tokens
        now = datetime.now(timezone.utc)
        cls.admin_token = jwt.encode({
            "user_id": 999,
            "email": "admin@dedcode.ai",
            "name": "System Administrator",
            "role": "ADMIN",
            "exp": int((now + timedelta(days=1)).timestamp())
        }, app.config["SECRET_KEY"], algorithm="HS256")

        cls.student_token = jwt.encode({
            "user_id": 1,
            "email": "yogesh@dedcode.ai",
            "name": "Yogesh Kumar",
            "role": "STUDENT",
            "exp": int((now + timedelta(days=1)).timestamp())
        }, app.config["SECRET_KEY"], algorithm="HS256")

    def test_01_governance_settings(self):
        """Test GET and PUT of system governance settings"""
        # 1. Get settings
        res = self.client.get("/api/admin/settings", headers={"Authorization": f"Bearer {self.admin_token}"})
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertIn("settings", data)
        rew_val = data["settings"]["module_credit_reward"]
        val = int(rew_val["value"]) if isinstance(rew_val, dict) else int(rew_val)
        self.assertEqual(val, 3)

        # 2. Update settings
        res = self.client.put("/api/admin/settings", 
                              headers={"Authorization": f"Bearer {self.admin_token}"},
                              json={
                                  "module_credit_reward": 5,
                                  "default_passing_score": 75,
                                  "video_watch_threshold_pct": 85
                              })
        self.assertEqual(res.status_code, 200)

        # Verify updated
        res = self.client.get("/api/admin/settings", headers={"Authorization": f"Bearer {self.admin_token}"})
        data = res.get_json()
        rew_val = data["settings"]["module_credit_reward"]
        val = int(rew_val["value"]) if isinstance(rew_val, dict) else int(rew_val)
        self.assertEqual(val, 5)

        # Reset back to default 3
        self.client.put("/api/admin/settings", 
                        headers={"Authorization": f"Bearer {self.admin_token}"},
                        json={"module_credit_reward": 3, "default_passing_score": 70, "video_watch_threshold_pct": 90})

    def test_02_admin_course_crud_and_duplication(self):
        """Test Course Creation, Update, Duplication, and Validation"""
        # Create course
        res = self.client.post("/api/admin/courses",
                               headers={"Authorization": f"Bearer {self.admin_token}"},
                               json={
                                   "title": "Quantum ML Engineering",
                                   "slug": "quantum-ml-engineering",
                                   "description": "Complete guide to Quantum Algorithms and Machine Learning.",
                                   "category": "Quantum Computing",
                                   "difficulty": "Advanced",
                                   "duration": "14 Weeks",
                                   "price_inr": 3500,
                                   "status": "DRAFT",
                                   "skills_covered": ["Qiskit", "Quantum Circuits", "Variational Quantum Eigensolvers"],
                                   "learning_outcomes": ["Build quantum circuits", "Train hybrid QNNs"]
                               })
        self.assertEqual(res.status_code, 201)
        course_id = res.get_json()["course"]["id"]

        # Add 2 modules
        res_m1 = self.client.post(f"/api/admin/courses/{course_id}/modules",
                                  headers={"Authorization": f"Bearer {self.admin_token}"},
                                  json={
                                      "title": "Module 1: Quantum Qubits",
                                      "slug": "m01",
                                      "order_index": 1,
                                      "description": "Introduction to Superposition & Entanglement"
                                  })
        self.assertEqual(res_m1.status_code, 201)
        m1_id = res_m1.get_json().get("module_id") or res_m1.get_json()["module"]["id"]

        res_m2 = self.client.post(f"/api/admin/courses/{course_id}/modules",
                                  headers={"Authorization": f"Bearer {self.admin_token}"},
                                  json={
                                      "title": "Module 2: Variational Algorithms",
                                      "slug": "m02",
                                      "order_index": 2,
                                      "description": "VQE and QAOA algorithms"
                                  })
        self.assertEqual(res_m2.status_code, 201)
        m2_id = res_m2.get_json().get("module_id") or res_m2.get_json()["module"]["id"]

        # Reorder modules
        res_reorder = self.client.post(f"/api/admin/courses/{course_id}/modules/reorder",
                                       headers={"Authorization": f"Bearer {self.admin_token}"},
                                       json={
                                           "module_orders": [
                                               {"module_id": m2_id, "order_index": 1},
                                               {"module_id": m1_id, "order_index": 2}
                                           ]
                                       })
        self.assertEqual(res_reorder.status_code, 200)

        # Test Course Duplication
        res_dup = self.client.post(f"/api/admin/courses/{course_id}/duplicate",
                                   headers={"Authorization": f"Bearer {self.admin_token}"})
        self.assertEqual(res_dup.status_code, 201)
        dup_course = res_dup.get_json()["course"]
        self.assertTrue("Copy" in dup_course["title"] or "(Copy)" in dup_course["title"])
        self.assertEqual(dup_course["status"], "DRAFT")

        # Cleanup duplicate and original course
        self.client.delete(f"/api/admin/courses/{dup_course['id']}", headers={"Authorization": f"Bearer {self.admin_token}"})
        self.client.delete(f"/api/admin/courses/{course_id}", headers={"Authorization": f"Bearer {self.admin_token}"})

    def test_03_content_items_and_file_upload_security(self):
        """Test Multi-Format Content Items, Upload Whitelist & Sanitization"""
        # Create a fresh course & module for content items
        res_c = self.client.post("/api/admin/courses",
                                 headers={"Authorization": f"Bearer {self.admin_token}"},
                                 json={"title": "Content Items Test Course", "status": "DRAFT", "price_inr": 1000})
        c_id = res_c.get_json()["course"]["id"]
        res_m = self.client.post(f"/api/admin/courses/{c_id}/modules",
                                 headers={"Authorization": f"Bearer {self.admin_token}"},
                                 json={"title": "Content Module", "order_index": 1})
        m_id = res_m.get_json().get("module_id") or res_m.get_json()["module"]["id"]

        # 1. Add Text Content Item
        res_text = self.client.post(f"/api/admin/modules/{m_id}/content-items",
                                    headers={"Authorization": f"Bearer {self.admin_token}"},
                                    json={
                                        "title": "Quantum Principles Guide",
                                        "item_type": "TEXT",
                                        "is_required": True,
                                        "content_data": {"markdown": "# Quantum Basics\nSuperposition is key."}
                                    })
        self.assertEqual(res_text.status_code, 201)
        ci_id = res_text.get_json()["content_item"]["id"]

        # 2. Add Code Content Item
        res_code = self.client.post(f"/api/admin/modules/{m_id}/content-items",
                                    headers={"Authorization": f"Bearer {self.admin_token}"},
                                    json={
                                        "title": "Circuit Code Example",
                                        "item_type": "CODE",
                                        "is_required": True,
                                        "content_data": {
                                            "language": "python",
                                            "code": "from qiskit import QuantumCircuit\nqc = QuantumCircuit(2)",
                                            "filename": "quantum_bell_state.py"
                                        }
                                    })
        self.assertEqual(res_code.status_code, 201)

        # 3. Test File Upload Security (Rule 6)
        # 3a. Forbidden executable file (.py, .exe, .sh)
        bad_file = (io.BytesIO(b"print('malicious')"), "exploit.py")
        res_bad = self.client.post("/api/admin/upload",
                                   headers={"Authorization": f"Bearer {self.admin_token}"},
                                   data={"file": bad_file},
                                   content_type="multipart/form-data")
        self.assertEqual(res_bad.status_code, 400)
        self.assertIn("strictly prohibited", res_bad.get_json()["error"])

        # 3b. Valid PDF document
        good_pdf = (io.BytesIO(b"%PDF-1.4 Mock PDF Content"), "quantum_cheatsheet.pdf")
        res_good = self.client.post("/api/admin/upload",
                                    headers={"Authorization": f"Bearer {self.admin_token}"},
                                    data={"file": good_pdf},
                                    content_type="multipart/form-data")
        self.assertIn(res_good.status_code, (200, 201))
        self.assertIn("file_url", res_good.get_json())
        pdf_url = res_good.get_json()["file_url"]

        # 4. Add PDF Content Item using uploaded URL
        res_pdf = self.client.post(f"/api/admin/modules/{m_id}/content-items",
                                   headers={"Authorization": f"Bearer {self.admin_token}"},
                                   json={
                                       "title": "Quantum Cheatsheet PDF",
                                       "item_type": "PDF",
                                       "is_required": False,
                                       "content_data": {"url": pdf_url, "caption": "Official Cheatsheet"}
                                   })
        self.assertEqual(res_pdf.status_code, 201)

        # 5. Clean up course
        self.client.delete(f"/api/admin/courses/{c_id}", headers={"Authorization": f"Bearer {self.admin_token}"})

    def test_04_assessment_sanitization_and_student_quiz_flow(self):
        """Test Authoring Quiz, Student Concealment (Rule 3), Submission, Idempotent Reward (Rule 4)"""
        # Create a dedicated published course & module for this test
        res_c = self.client.post("/api/admin/courses",
                                 headers={"Authorization": f"Bearer {self.admin_token}"},
                                 json={
                                     "title": "Quiz Flow Test Course",
                                     "slug": "quiz-flow-test-course",
                                     "description": "Testing assessment security and submissions.",
                                     "status": "PUBLISHED",
                                     "price_inr": 2000
                                 })
        course_id = res_c.get_json()["course"]["id"]

        res_m = self.client.post(f"/api/admin/courses/{course_id}/modules",
                                 headers={"Authorization": f"Bearer {self.admin_token}"},
                                 json={
                                     "title": "Quiz Test Module 1",
                                     "slug": "quiz-m01",
                                     "order_index": 1,
                                     "description": "Module 1 description"
                                 })
        module_id = res_m.get_json().get("module_id") or res_m.get_json()["module"]["id"]

        # Enroll student into this course
        conn = get_db_connection()
        cur = conn.cursor()
        cur.execute("INSERT INTO enrollments (user_id, course_id, status, progress_pct) VALUES (1, ?, 'ACTIVE', 0) ON CONFLICT(user_id, course_id) DO NOTHING", (course_id,))
        conn.commit()
        conn.close()

        # 1. Admin authors 2 questions (with answers and explanations)
        questions = [
            {
                "id": 1,
                "question": "What is the primary unit of quantum computation?",
                "type": "mcq",
                "options": ["Bit", "Qubit", "Byte", "Trit"],
                "answer": "Qubit",
                "explanation": "A qubit (quantum bit) is the basic unit of information in quantum computing."
            },
            {
                "id": 2,
                "question": "Quantum superposition allows qubits to exist in multiple states simultaneously.",
                "type": "true_false",
                "options": ["True", "False"],
                "answer": "True",
                "explanation": "Superposition is a fundamental principle of quantum mechanics."
            }
        ]
        res_save = self.client.post(f"/api/admin/modules/{module_id}/assessment",
                                    headers={"Authorization": f"Bearer {self.admin_token}"},
                                    json={"questions": questions})
        self.assertEqual(res_save.status_code, 200)

        # 2. Student fetches module (Rule 3: answers & explanations MUST NOT be in JSON)
        res_get = self.client.get(f"/api/courses/quiz-flow-test-course/modules/quiz-m01",
                                  headers={"Authorization": f"Bearer {self.student_token}"})
        self.assertEqual(res_get.status_code, 200)
        data = res_get.get_json()
        student_questions = data.get("questions", [])
        self.assertGreater(len(student_questions), 0)

        for sq in student_questions:
            self.assertNotIn("answer", sq, "Security Violation: Correct answer was leaked in student API!")
            self.assertNotIn("explanation", sq, "Security Violation: Explanation was leaked in student API before submission!")

        # 3. Student submits correct answers
        submission = {
            "answers": {
                "1": "Qubit",
                "2": "True"
            }
        }
        res_submit = self.client.post(f"/api/modules/quiz-m01/submit-assessment",
                                      headers={"Authorization": f"Bearer {self.student_token}"},
                                      json=submission)
        self.assertEqual(res_submit.status_code, 200)
        res_data = res_submit.get_json()
        self.assertTrue(res_data["passed"])
        self.assertEqual(res_data["score_pct"], 100)
        # Check explanations are now revealed with results
        self.assertTrue(len(res_data["results"]) > 0)
        self.assertIn("explanation", res_data["results"][0])

        # 4. Retake assessment: Credits awarded must be 0 (Idempotency Rule 4)
        res_retake = self.client.post(f"/api/modules/quiz-m01/submit-assessment",
                                      headers={"Authorization": f"Bearer {self.student_token}"},
                                      json=submission)
        self.assertEqual(res_retake.status_code, 200)
        self.assertEqual(res_retake.get_json()["credits_awarded"], 0, "Security Violation: Retake awarded duplicate credits!")

    def test_05_admin_preview_mode_zero_write(self):
        """Test Admin Preview Mode (Rule 9): view unpublished course, take quiz with ZERO writes"""
        # Create a DRAFT course
        res = self.client.post("/api/admin/courses",
                               headers={"Authorization": f"Bearer {self.admin_token}"},
                               json={
                                   "title": "Secret Draft AI Course",
                                   "slug": "secret-draft-ai",
                                   "description": "Unpublished experimental curriculum.",
                                   "status": "DRAFT",
                                   "price_inr": 1500
                               })
        course_id = res.get_json()["course"]["id"]

        res_m = self.client.post(f"/api/admin/courses/{course_id}/modules",
                                 headers={"Authorization": f"Bearer {self.admin_token}"},
                                 json={
                                     "title": "Draft Module 1",
                                     "slug": "draft-m01",
                                     "order_index": 1,
                                     "description": "Testing preview mode"
                                 })
        module_id = res_m.get_json().get("module_id") or res_m.get_json()["module"]["id"]

        # Add a question
        self.client.post(f"/api/admin/modules/{module_id}/assessment",
                         headers={"Authorization": f"Bearer {self.admin_token}"},
                         json={
                             "questions": [{
                                 "id": 1,
                                 "question": "Is preview mode active?",
                                 "type": "true_false",
                                 "options": ["True", "False"],
                                 "answer": "True",
                                 "explanation": "Yes, preview mode is active."
                             }]
                         })

        # Regular student tries to access draft course (Rule 8: discoverability blocked)
        res_student = self.client.get(f"/api/courses/secret-draft-ai/modules/draft-m01",
                                      headers={"Authorization": f"Bearer {self.student_token}"})
        self.assertIn(res_student.status_code, (403, 404))

        # Admin accesses in preview mode
        res_preview = self.client.get(f"/api/courses/secret-draft-ai/modules/draft-m01?preview=true",
                                      headers={
                                          "Authorization": f"Bearer {self.admin_token}",
                                          "X-Admin-Preview": "true"
                                      })
        self.assertEqual(res_preview.status_code, 200)

        # Admin submits quiz in preview mode
        res_prev_submit = self.client.post("/api/modules/draft-m01/submit-assessment?preview=true",
                                           headers={
                                               "Authorization": f"Bearer {self.admin_token}",
                                               "X-Admin-Preview": "true"
                                           },
                                           json={"answers": {"1": "True"}})
        self.assertEqual(res_prev_submit.status_code, 200)
        prev_data = res_prev_submit.get_json()
        self.assertTrue(prev_data["passed"])
        self.assertEqual(prev_data["credits_awarded"], 0)
        self.assertIn("PREVIEW MODE", prev_data["message"].upper())

        # Verify ZERO writes occurred in learning_progress or credit_transactions for this preview
        conn = get_db_connection()
        c = conn.cursor()
        c.execute("SELECT COUNT(*) as count FROM learning_progress WHERE module_id = ? AND user_id = 999", (module_id,))
        self.assertEqual(c.fetchone()["count"], 0)
        c.execute("SELECT COUNT(*) as count FROM credit_transactions WHERE module_id = ? AND user_id = 999", (module_id,))
        self.assertEqual(c.fetchone()["count"], 0)
        conn.close()

        # Clean up
        self.client.delete(f"/api/admin/courses/{course_id}", headers={"Authorization": f"Bearer {self.admin_token}"})

    def test_06_active_enrollment_delete_protection(self):
        """Test Rule 8: Deleting course with active enrollments is blocked"""
        # Create a course and add an active enrollment to test protection
        res_c = self.client.post("/api/admin/courses",
                                 headers={"Authorization": f"Bearer {self.admin_token}"},
                                 json={"title": "Enrollment Delete Protect Test", "status": "PUBLISHED", "price_inr": 2000})
        course_id = res_c.get_json()["course"]["id"]

        conn = get_db_connection()
        c = conn.cursor()
        c.execute("INSERT INTO enrollments (user_id, course_id, status) VALUES (1, ?, 'ACTIVE')", (course_id,))
        conn.commit()
        conn.close()

        res_del = self.client.delete(f"/api/admin/courses/{course_id}",
                                     headers={"Authorization": f"Bearer {self.admin_token}"})
        self.assertEqual(res_del.status_code, 400)
        self.assertIn("active student enrollment", res_del.get_json()["error"].lower())

        # Cleanup enrollment and delete
        conn = get_db_connection()
        c = conn.cursor()
        c.execute("DELETE FROM enrollments WHERE course_id = ?", (course_id,))
        conn.commit()
        conn.close()
        self.client.delete(f"/api/admin/courses/{course_id}", headers={"Authorization": f"Bearer {self.admin_token}"})

        # Cleanup enrollment and delete
        conn = get_db_connection()
        c = conn.cursor()
        c.execute("DELETE FROM enrollments WHERE course_id = ?", (course_id,))
        conn.commit()
        conn.close()
        self.client.delete(f"/api/admin/courses/{course_id}", headers={"Authorization": f"Bearer {self.admin_token}"})

    def test_07_role_security_enforcement(self):
        """Test Rule 1: Student token rejected from all admin endpoints"""
        endpoints = [
            ("GET", "/api/admin/settings"),
            ("PUT", "/api/admin/settings"),
            ("GET", "/api/admin/courses"),
            ("POST", "/api/admin/courses"),
            ("POST", "/api/admin/upload"),
        ]

        for method, ep in endpoints:
            if method == "GET":
                res = self.client.get(ep, headers={"Authorization": f"Bearer {self.student_token}"})
            elif method == "PUT":
                res = self.client.put(ep, headers={"Authorization": f"Bearer {self.student_token}"}, json={})
            else:
                res = self.client.post(ep, headers={"Authorization": f"Bearer {self.student_token}"}, json={})
            
            self.assertIn(res.status_code, [401, 403], f"Security failure on {method} {ep}: Student was not rejected!")

if __name__ == "__main__":
    unittest.main()
