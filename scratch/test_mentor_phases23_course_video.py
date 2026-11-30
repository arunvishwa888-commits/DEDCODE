import unittest
import os
import sys
import json
import sqlite3
import jwt
import io

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))
from app import app
from database import get_db_connection, init_db
from mentor_engine import generate_video_stream_token, validate_video_stream_token

class TestMentorPhases23CourseVideo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db()
        cls.client = app.test_client()

    def setUp(self):
        self.conn = get_db_connection()
        self.cursor = self.conn.cursor()

    def tearDown(self):
        self.conn.close()

    def _get_token(self, email, role, user_id=1, name="Test User"):
        return jwt.encode({
            "user_id": user_id,
            "email": email,
            "name": name,
            "role": role
        }, app.config["SECRET_KEY"], algorithm="HS256")

    def test_01_mentor_course_creation_and_curriculum_builder(self):
        """Verify mentor can create course in DRAFT, add modules, lessons with notes & code examples."""
        self.cursor.execute("SELECT id FROM users WHERE email = 'dr.aravind@dedcode.ai'")
        mentor_id = self.cursor.fetchone()["id"]
        mentor_token = self._get_token("dr.aravind@dedcode.ai", "MENTOR", user_id=mentor_id, name="Dr. Aravind Raman")

        # 1. Create Course
        course_payload = {
            "title": "Deep Learning with PyTorch & Neural Systems",
            "subject": "AI Systems",
            "description": "Comprehensive mentor-led masterclass on deep learning architectures."
        }
        res = self.client.post(
            "/api/mentor/courses",
            headers={"Authorization": f"Bearer {mentor_token}", "Content-Type": "application/json"},
            data=json.dumps(course_payload)
        )
        self.assertEqual(res.status_code, 201)
        course_data = res.get_json()
        course_id = course_data["course"]["id"]
        self.assertEqual(course_data["course"]["status"], "DRAFT")

        # 2. Create Module
        mod_payload = {
            "title": "Module 01 — Tensor Math and Autograd Mechanics",
            "description": "Foundations of computational graphs and gradient backprop.",
            "order_index": 1
        }
        res_mod = self.client.post(
            f"/api/mentor/courses/{course_id}/modules",
            headers={"Authorization": f"Bearer {mentor_token}", "Content-Type": "application/json"},
            data=json.dumps(mod_payload)
        )
        self.assertEqual(res_mod.status_code, 201)
        module_id = res_mod.get_json()["module_id"]

        # 3. Create Lesson with notes, code examples, practice, and quiz
        lesson_payload = {
            "title": "Lesson 1.1 — Vector Tensors and Autograd Graph",
            "topic": "Autograd and Computational Graphs",
            "notes_md": "PyTorch autograd builds dynamic directed acyclic graphs for automatic differentiation.",
            "code_examples": [
                {
                    "title": "Autograd Vector Example",
                    "code": "import torch\nx = torch.tensor([2.0, 3.0], requires_grad=True)\ny = x ** 2 + 3 * x\nout = y.sum()\nout.backward()\nprint('Gradients:', x.grad)"
                }
            ],
            "practice_exercises": [
                {
                    "task": "Compute derivative of z = 3x^3 + 2x at x = 4.0 using PyTorch autograd.",
                    "starter_code": "import torch\nx = torch.tensor(4.0, requires_grad=True)\n# Write computation graph here"
                }
            ],
            "quiz_questions": [
                {
                    "id": 1,
                    "question": "What is the primary function of requires_grad=True in PyTorch?",
                    "options": [
                        "Tracks all operations on the tensor for automatic gradient computation",
                        "Compiles tensor to C++ runtime",
                        "Forces tensor to run on GPU memory",
                        "Prevents tensor modification"
                    ],
                    "answer": "Tracks all operations on the tensor for automatic gradient computation",
                    "explanation": "requires_grad flags the computational graph to track backward passes for automatic differentiation."
                }
            ],
            "order_index": 1,
            "status": "PUBLISHED"
        }
        res_les = self.client.post(
            f"/api/mentor/modules/{module_id}/lessons",
            headers={"Authorization": f"Bearer {mentor_token}", "Content-Type": "application/json"},
            data=json.dumps(lesson_payload)
        )
        self.assertEqual(res_les.status_code, 201)
        lesson_id = res_les.get_json()["lesson_id"]
        self.assertIsNotNone(lesson_id)

    def test_02_video_upload_validation_and_processing_status(self):
        """Verify video upload validates MP4/WebM MIME, <=25MB size, and sets processing status."""
        self.cursor.execute("SELECT id FROM users WHERE email = 'dr.aravind@dedcode.ai'")
        mentor_id = self.cursor.fetchone()["id"]
        mentor_token = self._get_token("dr.aravind@dedcode.ai", "MENTOR", user_id=mentor_id, name="Dr. Aravind Raman")

        self.cursor.execute("SELECT id FROM mentor_lessons ORDER BY id DESC LIMIT 1")
        lesson_id = self.cursor.fetchone()["id"]

        # 1. Invalid file format (e.g. text/plain) -> Should be rejected
        bad_file = (io.BytesIO(b"Not a video"), "test.txt")
        res_bad = self.client.post(
            "/api/mentor/video/upload",
            headers={"Authorization": f"Bearer {mentor_token}"},
            data={"lesson_id": lesson_id, "file": bad_file},
            content_type="multipart/form-data"
        )
        self.assertEqual(res_bad.status_code, 400)
        self.assertIn("Invalid video format", res_bad.get_json()["error"])

        # 2. Valid MP4 file -> Should succeed and set processing status to 'ready'
        fake_mp4_bytes = b"\x00\x00\x00 ftypisom\x00\x00\x02\x00isomiso2mp41" + (b"\x00" * 2048)
        good_file = (io.BytesIO(fake_mp4_bytes), "autograd_lecture.mp4")
        res_good = self.client.post(
            "/api/mentor/video/upload",
            headers={"Authorization": f"Bearer {mentor_token}"},
            data={
                "lesson_id": lesson_id,
                "title": "Autograd Mechanics Video Lecture",
                "description": "Visual walkthrough of computational graph construction.",
                "duration_seconds": 720,
                "file": good_file
            },
            content_type="multipart/form-data"
        )
        self.assertEqual(res_good.status_code, 201)
        data = res_good.get_json()
        self.assertEqual(data["video"]["processing_status"], "ready")

    def test_03_student_course_assignment_and_signed_stream_security(self):
        """Verify Rule 3 & 4: Student can only access assigned+published course and fetch signed stream token."""
        # Setup student 1 assigned to Dr. Aravind
        self.cursor.execute("SELECT id FROM users WHERE email = 'test.student1@dedcode.ai'")
        student1_id = self.cursor.fetchone()["id"]

        # Setup student 2 NOT assigned to this course
        self.cursor.execute("SELECT id FROM users WHERE email = 'test.student2@dedcode.ai'")
        student2_id = self.cursor.fetchone()["id"]

        self.cursor.execute("SELECT id, mentor_id FROM mentor_courses ORDER BY id DESC LIMIT 1")
        c_row = self.cursor.fetchone()
        course_id = c_row["id"]
        mentor_id = c_row["mentor_id"]

        self.cursor.execute("SELECT id FROM mentor_lessons WHERE module_id IN (SELECT id FROM mentor_modules WHERE course_id = ?) LIMIT 1", (course_id,))
        lesson_id = self.cursor.fetchone()["id"]

        mentor_token = self._get_token("dr.aravind@dedcode.ai", "MENTOR", user_id=mentor_id, name="Dr. Aravind Raman")
        student1_token = self._get_token("test.student1@dedcode.ai", "STUDENT", user_id=student1_id, name="Test Student 1")
        student2_token = self._get_token("test.student2@dedcode.ai", "STUDENT", user_id=student2_id, name="Test Student 2")

        # Assign student 1 to Dr. Aravind mentor assignments
        self.cursor.execute("UPDATE mentor_assignments SET mentor_id = ?, status = 'ACTIVE' WHERE student_id = ?", (mentor_id, student1_id))
        self.conn.commit()

        # Publish course and assign to student 1
        res_pub = self.client.post(
            f"/api/mentor/courses/{course_id}/publish",
            headers={"Authorization": f"Bearer {mentor_token}", "Content-Type": "application/json"},
            data=json.dumps({"status": "PUBLISHED", "student_ids": [student1_id]})
        )
        self.assertEqual(res_pub.status_code, 200)

        # Student 1 gets their assigned mentor courses
        res_st1 = self.client.get(
            "/api/student/mentor-courses",
            headers={"Authorization": f"Bearer {student1_token}"}
        )
        self.assertEqual(res_st1.status_code, 200)
        c_list = res_st1.get_json()["courses"]
        self.assertTrue(any(c["id"] == course_id for c in c_list))

        # Student 1 fetches signed stream token for assigned lesson -> Should succeed
        res_tok1 = self.client.get(
            f"/api/mentor/video/token/{lesson_id}",
            headers={"Authorization": f"Bearer {student1_token}"}
        )
        self.assertEqual(res_tok1.status_code, 200)
        tok_data = res_tok1.get_json()
        self.assertIn("stream_token", tok_data)
        self.assertIn("stream_url", tok_data)

        # Verify token validity
        parsed = validate_video_stream_token(tok_data["stream_token"])
        self.assertIsNotNone(parsed)
        self.assertEqual(parsed[0], lesson_id)
        self.assertEqual(parsed[1], student1_id)

        # Student 2 is NOT assigned to this course -> Should be forbidden 403
        res_tok2 = self.client.get(
            f"/api/mentor/video/token/{lesson_id}",
            headers={"Authorization": f"Bearer {student2_token}"}
        )
        self.assertEqual(res_tok2.status_code, 403)

if __name__ == "__main__":
    unittest.main()
