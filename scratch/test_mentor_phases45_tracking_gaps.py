import unittest
import os
import sys
import json
import sqlite3
import jwt

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))
from app import app
from database import get_db_connection, init_db

class TestMentorPhases45TrackingGaps(unittest.TestCase):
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

    def test_01_behavior_event_logging_and_progress_tracking(self):
        """Verify behavior events (watch %, time, pauses) update lesson progress on server (Rule 5)."""
        self.cursor.execute("SELECT id FROM users WHERE email = 'test.student1@dedcode.ai'")
        student_id = self.cursor.fetchone()["id"]
        token = self._get_token("test.student1@dedcode.ai", "STUDENT", user_id=student_id, name="Test Student 1")

        self.cursor.execute("SELECT id FROM mentor_lessons ORDER BY id DESC LIMIT 1")
        lesson_id = self.cursor.fetchone()["id"]

        # Log video watch event
        event_payload = {
            "event_type": "VIDEO_WATCH_PROGRESS",
            "lesson_id": lesson_id,
            "metadata": {
                "watch_pct": 95,
                "time_spent_seconds": 680,
                "last_position_seconds": 680.5,
                "pauses_count": 2
            }
        }
        res = self.client.post(
            "/api/mentor/behavior-event",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            data=json.dumps(event_payload)
        )
        self.assertEqual(res.status_code, 200)

        # Check that server-side progress was recorded and marked completed (>= 90%)
        self.cursor.execute("SELECT completed, watch_pct, time_spent_seconds FROM mentor_lesson_progress WHERE user_id = ? AND lesson_id = ?", (student_id, lesson_id))
        p_row = self.cursor.fetchone()
        self.assertIsNotNone(p_row)
        self.assertEqual(p_row["completed"], 1)
        self.assertEqual(p_row["watch_pct"], 95)
        self.assertEqual(p_row["time_spent_seconds"], 680)

    def test_02_lesson_grounded_ai_tutor_rule_7(self):
        """Verify Lesson AI Tutor answers from approved lesson content and supports code, simple terms, and Tamil."""
        self.cursor.execute("SELECT id FROM mentor_lessons ORDER BY id DESC LIMIT 1")
        lesson_id = self.cursor.fetchone()["id"]

        # 1. Code example request
        res_code = self.client.post(
            "/api/mentor/ai-tutor",
            headers={"Content-Type": "application/json"},
            data=json.dumps({"lesson_id": lesson_id, "question": "Can you give me an example code of autograd?"})
        )
        self.assertEqual(res_code.status_code, 200)
        c_data = res_code.get_json()
        self.assertIn("```python", c_data["answer"])
        self.assertTrue(c_data["grounded"])

        # 2. Tamil instruction request
        res_tamil = self.client.post(
            "/api/mentor/ai-tutor",
            headers={"Content-Type": "application/json"},
            data=json.dumps({"lesson_id": lesson_id, "question": "Explain autograd", "language": "Tamil"})
        )
        self.assertEqual(res_tamil.status_code, 200)
        t_data = res_tamil.get_json()
        self.assertIn("Tamil Lesson AI Tutor", t_data["answer"])

    def test_03_quiz_submission_gap_detection_and_recovery_recommendation(self):
        """Verify quiz evaluation records score, creates learning debt on failure, and adds recovery recommendation."""
        self.cursor.execute("SELECT id FROM users WHERE email = 'test.student1@dedcode.ai'")
        student_id = self.cursor.fetchone()["id"]
        token = self._get_token("test.student1@dedcode.ai", "STUDENT", user_id=student_id, name="Test Student 1")

        self.cursor.execute("SELECT id FROM mentor_lessons ORDER BY id DESC LIMIT 1")
        lesson_id = self.cursor.fetchone()["id"]

        # Submit incorrect answer (0% score)
        wrong_answers = {"1": "Compiles tensor to C++ runtime"}
        res_quiz = self.client.post(
            f"/api/mentor/lessons/{lesson_id}/submit-quiz",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            data=json.dumps({"answers": wrong_answers})
        )
        self.assertEqual(res_quiz.status_code, 200)
        q_data = res_quiz.get_json()
        self.assertEqual(q_data["score"], 0)
        self.assertFalse(q_data["passed"])

        # Verify learning debt entry is Unresolved
        self.cursor.execute("SELECT status, learning_debt_pct FROM learning_debt WHERE user_id = ? AND status = 'Unresolved'", (student_id,))
        ld_row = self.cursor.fetchone()
        self.assertIsNotNone(ld_row)
        self.assertEqual(ld_row["learning_debt_pct"], 100)

        # Verify actionable recovery recommendation generated with stored reason (Phase 5)
        self.cursor.execute("SELECT * FROM mentor_recommendations WHERE user_id = ? AND lesson_id = ?", (student_id, lesson_id))
        rec_row = self.cursor.fetchone()
        self.assertIsNotNone(rec_row)
        self.assertEqual(rec_row["recommendation_type"], "RECOVERY_QUIZ")
        self.assertIn("Review & Recovery", rec_row["title"])
        self.assertIn("Quiz score was 0%", rec_row["reason"])

    def test_04_mentor_analytics_view(self):
        """Verify mentor can inspect student's learning debt, quiz results, and recommendations."""
        self.cursor.execute("SELECT id FROM users WHERE email = 'dr.aravind@dedcode.ai'")
        mentor_id = self.cursor.fetchone()["id"]
        mentor_token = self._get_token("dr.aravind@dedcode.ai", "MENTOR", user_id=mentor_id, name="Dr. Aravind Raman")

        self.cursor.execute("SELECT id FROM users WHERE email = 'test.student1@dedcode.ai'")
        student_id = self.cursor.fetchone()["id"]

        res = self.client.get(
            f"/api/mentor/analytics/student/{student_id}",
            headers={"Authorization": f"Bearer {mentor_token}"}
        )
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertIn("learning_debts", data)
        self.assertIn("recommendations", data)
        self.assertIn("lessons_progress", data)
        self.assertTrue(len(data["learning_debts"]) > 0)
        self.assertTrue(len(data["recommendations"]) > 0)

if __name__ == "__main__":
    unittest.main()
