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

class TestMentorEndToEnd(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db()
        cls.client = app.test_client()

    def setUp(self):
        self.conn = get_db_connection()
        self.cursor = self.conn.cursor()
        self.cursor.execute("UPDATE mentor_profiles SET capacity = 10")
        self.conn.commit()

    def tearDown(self):
        self.conn.close()

    def _get_token(self, email, role, user_id=1, name="Test User"):
        return jwt.encode({
            "user_id": user_id,
            "email": email,
            "name": name,
            "role": role
        }, app.config["SECRET_KEY"], algorithm="HS256")

    def test_full_mentor_led_learning_lifecycle(self):
        """Complete End-to-End Test for Mentor-Led Personalized Learning System."""
        
        # -------------------------------------------------------------
        # STEP 1: STUDENT REGISTRATION
        # -------------------------------------------------------------
        reg_payload = {
            "name": "Karthik Raja",
            "email": "karthik.raja@dedcode.ai",
            "password": "password123"
        }
        res_reg = self.client.post(
            "/api/auth/register",
            headers={"Content-Type": "application/json"},
            data=json.dumps(reg_payload)
        )
        self.assertIn(res_reg.status_code, [200, 400]) # 400 if already created in rerun
        
        self.cursor.execute("SELECT id FROM users WHERE email = 'karthik.raja@dedcode.ai'")
        student_id = self.cursor.fetchone()["id"]
        student_token = self._get_token("karthik.raja@dedcode.ai", "STUDENT", user_id=student_id, name="Karthik Raja")

        # -------------------------------------------------------------
        # STEP 2: COMPLETE LEARNING PROFILE (ONBOARDING & ALLOCATION)
        # -------------------------------------------------------------
        profile_data = {
            "degree_course": "B.E. Artificial Intelligence & Data Science",
            "skill_level": "BEGINNER",
            "technical_skills": ["Python", "Pandas"],
            "interests": ["Machine Learning", "Deep Learning", "Python Programming"],
            "preferred_subjects": ["Machine Learning", "Python Programming"],
            "career_interest": "Machine Learning Engineer",
            "preferred_language": "Tamil",
            "learning_preference": "practical",
            "goals_text": "Master PyTorch models and computer vision systems."
        }
        res_prof = self.client.post(
            "/api/student/learning-profile",
            headers={"Authorization": f"Bearer {student_token}", "Content-Type": "application/json"},
            data=json.dumps(profile_data)
        )
        self.assertEqual(res_prof.status_code, 200)
        p_data = res_prof.get_json()
        self.assertEqual(p_data["allocation"]["status"], "ASSIGNED")
        mentor_id = p_data["allocation"]["mentor_id"]
        self.assertIsNotNone(mentor_id)

        mentor_token = self._get_token("dr.aravind@dedcode.ai", "MENTOR", user_id=mentor_id, name="Dr. Aravind Raman")

        # -------------------------------------------------------------
        # STEP 3: MENTOR LOGS IN & VIEWS ASSIGNED STUDENTS
        # -------------------------------------------------------------
        res_m_students = self.client.get(
            "/api/mentor/students",
            headers={"Authorization": f"Bearer {mentor_token}"}
        )
        self.assertEqual(res_m_students.status_code, 200)
        assigned_list = res_m_students.get_json()["students"]
        self.assertTrue(any(s["student_id"] == student_id for s in assigned_list))

        # Check single student detail view
        res_s_detail = self.client.get(
            f"/api/mentor/students/{student_id}",
            headers={"Authorization": f"Bearer {mentor_token}"}
        )
        self.assertEqual(res_s_detail.status_code, 200)
        s_detail = res_s_detail.get_json()
        self.assertEqual(s_detail["student"]["name"], "Karthik Raja")
        self.assertEqual(s_detail["profile"]["preferred_language"], "Tamil")

        # -------------------------------------------------------------
        # STEP 4: MENTOR CREATES CUSTOM COURSE, MODULE, LESSON
        # -------------------------------------------------------------
        # Create Course
        c_res = self.client.post(
            "/api/mentor/courses",
            headers={"Authorization": f"Bearer {mentor_token}", "Content-Type": "application/json"},
            data=json.dumps({
                "title": "Computer Vision & CNN Architectures",
                "subject": "Machine Learning",
                "description": "Tailored deep learning course for Karthik Raja."
            })
        )
        self.assertEqual(c_res.status_code, 201)
        course_id = c_res.get_json()["course"]["id"]
        course_slug = c_res.get_json()["course"]["slug"]

        # Create Module
        m_res = self.client.post(
            f"/api/mentor/courses/{course_id}/modules",
            headers={"Authorization": f"Bearer {mentor_token}", "Content-Type": "application/json"},
            data=json.dumps({
                "title": "Module 01 — 2D Convolutions & Feature Maps",
                "description": "Convolutional kernel operations and stride mechanics.",
                "order_index": 1
            })
        )
        self.assertEqual(m_res.status_code, 201)
        module_id = m_res.get_json()["module_id"]

        # Create Lesson
        l_res = self.client.post(
            f"/api/mentor/modules/{module_id}/lessons",
            headers={"Authorization": f"Bearer {mentor_token}", "Content-Type": "application/json"},
            data=json.dumps({
                "title": "Lesson 1.1 — Spatial Filtering & Edge Kernels",
                "topic": "Spatial Convolution and Kernels",
                "notes_md": "A convolution matrix operates by sliding a kernel across an image grid.",
                "code_examples": [
                    {
                        "title": "Sobel Filter Implementation",
                        "code": "import numpy as np\nsobel_x = np.array([[-1, 0, 1], [-2, 0, 2], [-1, 0, 1]])\nprint('Kernel shape:', sobel_x.shape)"
                    }
                ],
                "quiz_questions": [
                    {
                        "id": 1,
                        "question": "What is the result of applying a 3x3 kernel with stride 1 on a 5x5 matrix without padding?",
                        "options": ["3x3 matrix", "5x5 matrix", "2x2 matrix", "4x4 matrix"],
                        "answer": "3x3 matrix",
                        "explanation": "Output size = (5 - 3) / 1 + 1 = 3x3."
                    }
                ],
                "order_index": 1,
                "status": "PUBLISHED"
            })
        )
        self.assertEqual(l_res.status_code, 201)
        lesson_id = l_res.get_json()["lesson_id"]

        # -------------------------------------------------------------
        # STEP 5: MENTOR UPLOADS LESSON VIDEO (MP4 VALIDATION & STATUS)
        # -------------------------------------------------------------
        fake_video = (io.BytesIO(b"\x00\x00\x00 ftypisom\x00\x00\x02\x00isomiso2mp41" + (b"\x00" * 4096)), "convolution_lecture.mp4")
        v_res = self.client.post(
            "/api/mentor/video/upload",
            headers={"Authorization": f"Bearer {mentor_token}"},
            data={
                "lesson_id": lesson_id,
                "title": "Kernel Convolution Walkthrough",
                "duration_seconds": 900,
                "language": "Tamil",
                "file": fake_video
            },
            content_type="multipart/form-data"
        )
        self.assertEqual(v_res.status_code, 201)
        self.assertEqual(v_res.get_json()["video"]["processing_status"], "ready")

        # -------------------------------------------------------------
        # STEP 6: MENTOR PUBLISHES COURSE & ASSIGNS TO STUDENT
        # -------------------------------------------------------------
        pub_res = self.client.post(
            f"/api/mentor/courses/{course_id}/publish",
            headers={"Authorization": f"Bearer {mentor_token}", "Content-Type": "application/json"},
            data=json.dumps({"status": "PUBLISHED", "student_ids": [student_id]})
        )
        self.assertEqual(pub_res.status_code, 200)

        # -------------------------------------------------------------
        # STEP 7: STUDENT DISCOVERS & OPENS ASSIGNED MENTOR COURSE
        # -------------------------------------------------------------
        st_courses_res = self.client.get(
            "/api/student/mentor-courses",
            headers={"Authorization": f"Bearer {student_token}"}
        )
        self.assertEqual(st_courses_res.status_code, 200)
        c_items = st_courses_res.get_json()["courses"]
        self.assertTrue(any(c["id"] == course_id for c in c_items))

        # Student opens lesson
        st_lesson_res = self.client.get(
            f"/api/student/mentor-courses/{course_slug}/lesson/1",
            headers={"Authorization": f"Bearer {student_token}"}
        )
        self.assertEqual(st_lesson_res.status_code, 200)
        les_data = st_lesson_res.get_json()
        self.assertEqual(les_data["lesson"]["title"], "Lesson 1.1 — Spatial Filtering & Edge Kernels")
        self.assertIsNotNone(les_data["lesson"]["stream_token"])

        # -------------------------------------------------------------
        # STEP 8: STUDENT STREAMS VIDEO & RECORDS BEHAVIOR TELEMETRY
        # -------------------------------------------------------------
        stream_tok = les_data["lesson"]["stream_token"]
        stream_res = self.client.get(f"/api/mentor/video/stream/{stream_tok}")
        self.assertEqual(stream_res.status_code, 200)

        # Log behavior watch event
        event_res = self.client.post(
            "/api/mentor/behavior-event",
            headers={"Authorization": f"Bearer {student_token}", "Content-Type": "application/json"},
            data=json.dumps({
                "event_type": "VIDEO_WATCH_PROGRESS",
                "lesson_id": lesson_id,
                "metadata": {
                    "watch_pct": 92,
                    "time_spent_seconds": 830,
                    "last_position_seconds": 830.0
                }
            })
        )
        self.assertEqual(event_res.status_code, 200)

        # -------------------------------------------------------------
        # STEP 9: STUDENT ASKS LESSON AI TUTOR (TAMIL & ENGLISH)
        # -------------------------------------------------------------
        tutor_res = self.client.post(
            "/api/mentor/ai-tutor",
            headers={"Content-Type": "application/json"},
            data=json.dumps({
                "lesson_id": lesson_id,
                "question": "Can you give me code example of sobel filter?",
                "language": "English"
            })
        )
        self.assertEqual(tutor_res.status_code, 200)
        self.assertIn("```python", tutor_res.get_json()["answer"])

        # -------------------------------------------------------------
        # STEP 10: STUDENT SUBMITS QUIZ & RECEIVES GAP / RECOVERY RECS
        # -------------------------------------------------------------
        # Submit correct answer -> Score 100%
        quiz_res = self.client.post(
            f"/api/mentor/lessons/{lesson_id}/submit-quiz",
            headers={"Authorization": f"Bearer {student_token}", "Content-Type": "application/json"},
            data=json.dumps({"answers": {"1": "3x3 matrix"}})
        )
        self.assertEqual(quiz_res.status_code, 200)
        self.assertEqual(quiz_res.get_json()["score"], 100)
        self.assertTrue(quiz_res.get_json()["passed"])

        # -------------------------------------------------------------
        # STEP 11: MENTOR INSPECTS REAL-TIME ANALYTICS
        # -------------------------------------------------------------
        an_res = self.client.get(
            f"/api/mentor/analytics/student/{student_id}",
            headers={"Authorization": f"Bearer {mentor_token}"}
        )
        self.assertEqual(an_res.status_code, 200)
        an_data = an_res.get_json()
        self.assertTrue(len(an_data["lessons_progress"]) > 0)
        self.assertEqual(an_data["lessons_progress"][0]["completed"], 1)
        self.assertEqual(an_data["lessons_progress"][0]["watch_pct"], 92)

if __name__ == "__main__":
    unittest.main()
