import unittest
import os
import sys
import json
import sqlite3
import jwt

sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "backend")))
from app import app
from database import get_db_connection, init_db

class TestMentorPhase1Allocation(unittest.TestCase):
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

    def test_01_public_mentors_list(self):
        """Verify public mentors endpoint returns active seeded mentors with capacity info."""
        res = self.client.get("/api/public/mentors")
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertIn("mentors", data)
        self.assertGreaterEqual(len(data["mentors"]), 3)
        
        mentor_emails = [m["email"] for m in data["mentors"]]
        self.assertIn("dr.aravind@dedcode.ai", mentor_emails)
        self.assertIn("priya.mentor@dedcode.ai", mentor_emails)
        self.assertIn("rahul.mentor@dedcode.ai", mentor_emails)

    def test_02_student_learning_profile_and_auto_allocation(self):
        """Verify student saves learning profile and is automatically allocated best matching mentor."""
        # Create a test student
        self.cursor.execute("SELECT id FROM users WHERE email = 'test.student1@dedcode.ai'")
        row = self.cursor.fetchone()
        if not row:
            self.cursor.execute("INSERT INTO users (email, password_hash, name, role) VALUES ('test.student1@dedcode.ai', 'hash', 'Test Student 1', 'STUDENT')")
            student_id = self.cursor.lastrowid
            self.conn.commit()
        else:
            student_id = row["id"]

        token = self._get_token("test.student1@dedcode.ai", "STUDENT", user_id=student_id, name="Test Student 1")
        
        profile_payload = {
            "degree_course": "B.Tech Computer Science",
            "skill_level": "BEGINNER",
            "technical_skills": ["Python", "NumPy"],
            "interests": ["Machine Learning", "Data Science"],
            "preferred_subjects": ["Machine Learning", "Python Programming"],
            "career_interest": "Machine Learning Engineer",
            "preferred_language": "Tamil",
            "learning_preference": "practical",
            "goals_text": "Become a senior ML engineer building production models."
        }

        res = self.client.post(
            "/api/student/learning-profile",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            data=json.dumps(profile_payload)
        )
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertIn("profile", data)
        self.assertIn("allocation", data)
        self.assertEqual(data["allocation"]["status"], "ASSIGNED")
        
        # Dr. Aravind or Priya teaches ML + Python + Tamil -> Highest score
        self.assertIn(data["allocation"]["mentor_name"], ["Dr. Aravind Raman", "Priya Sundaram"])
        self.assertGreaterEqual(data["allocation"]["match_score"], 70)
        self.assertTrue(len(data["allocation"]["match_reasons"]) > 0)

        # Verify active mentor endpoint
        get_res = self.client.get(
            "/api/student/learning-profile",
            headers={"Authorization": f"Bearer {token}"}
        )
        self.assertEqual(get_res.status_code, 200)
        get_data = get_res.get_json()
        self.assertIsNotNone(get_data["active_mentor"])
        self.assertIn(get_data["active_mentor"]["mentor_name"], ["Dr. Aravind Raman", "Priya Sundaram"])

    def test_03_admin_reassignment_audit_history(self):
        """Verify admin can reassign student to another mentor and history is preserved."""
        # Find student 1 and Priya mentor
        self.cursor.execute("SELECT id FROM users WHERE email = 'test.student1@dedcode.ai'")
        student_id = self.cursor.fetchone()["id"]
        
        self.cursor.execute("SELECT id FROM users WHERE email = 'priya.mentor@dedcode.ai'")
        priya_id = self.cursor.fetchone()["id"]

        self.cursor.execute("SELECT id FROM users WHERE email = 'admin@dedcode.ai'")
        admin_id = self.cursor.fetchone()["id"]

        admin_token = self._get_token("admin@dedcode.ai", "ADMIN", user_id=admin_id, name="DEDCODE Admin")

        reassign_payload = {
            "student_id": student_id,
            "mentor_id": priya_id,
            "reason": "Student requested focus on Data Science and SQL preprocessing"
        }

        res = self.client.post(
            "/api/admin/mentor-assign",
            headers={"Authorization": f"Bearer {admin_token}", "Content-Type": "application/json"},
            data=json.dumps(reassign_payload)
        )
        self.assertEqual(res.status_code, 200)

        # Verify exactly ONE ACTIVE assignment exists
        self.cursor.execute("SELECT COUNT(*) as cnt FROM mentor_assignments WHERE student_id = ? AND status = 'ACTIVE'", (student_id,))
        active_count = self.cursor.fetchone()["cnt"]
        self.assertEqual(active_count, 1)

        # Verify previous assignment is marked REASSIGNED
        self.cursor.execute("SELECT COUNT(*) as cnt FROM mentor_assignments WHERE student_id = ? AND status = 'REASSIGNED'", (student_id,))
        reassigned_count = self.cursor.fetchone()["cnt"]
        self.assertGreaterEqual(reassigned_count, 1)

    def test_04_mentor_student_authorization_rule_2(self):
        """Verify mentor can only access their own actively assigned students (Rule 2)."""
        self.cursor.execute("SELECT id FROM users WHERE email = 'test.student1@dedcode.ai'")
        student_id = self.cursor.fetchone()["id"]

        self.cursor.execute("SELECT id FROM users WHERE email = 'priya.mentor@dedcode.ai'")
        priya_id = self.cursor.fetchone()["id"]

        self.cursor.execute("SELECT id FROM users WHERE email = 'rahul.mentor@dedcode.ai'")
        rahul_id = self.cursor.fetchone()["id"]

        priya_token = self._get_token("priya.mentor@dedcode.ai", "MENTOR", user_id=priya_id, name="Priya Sundaram")
        rahul_token = self._get_token("rahul.mentor@dedcode.ai", "MENTOR", user_id=rahul_id, name="Rahul Sharma")

        # Priya is currently actively assigned to Student 1 -> Should succeed
        res_priya = self.client.get(
            f"/api/mentor/students/{student_id}",
            headers={"Authorization": f"Bearer {priya_token}"}
        )
        self.assertEqual(res_priya.status_code, 200)
        p_data = res_priya.get_json()
        self.assertEqual(p_data["student"]["id"], student_id)

        # Rahul is NOT assigned to Student 1 -> Should return 403 Forbidden
        res_rahul = self.client.get(
            f"/api/mentor/students/{student_id}",
            headers={"Authorization": f"Bearer {rahul_token}"}
        )
        self.assertEqual(res_rahul.status_code, 403)
        r_data = res_rahul.get_json()
        self.assertIn("error", r_data)

    def test_05_unassigned_queue_on_capacity_limit(self):
        """Verify student is placed in unassigned queue if mentor capacity is full."""
        # Create student 2
        self.cursor.execute("SELECT id FROM users WHERE email = 'test.student2@dedcode.ai'")
        row = self.cursor.fetchone()
        if not row:
            self.cursor.execute("INSERT INTO users (email, password_hash, name, role) VALUES ('test.student2@dedcode.ai', 'hash', 'Test Student 2', 'STUDENT')")
            student_id = self.cursor.lastrowid
            self.conn.commit()
        else:
            student_id = row["id"]

        # Temporarily set all mentors capacity to 0
        self.cursor.execute("UPDATE mentor_profiles SET capacity = 0")
        self.conn.commit()

        token = self._get_token("test.student2@dedcode.ai", "STUDENT", user_id=student_id, name="Test Student 2")
        res = self.client.post(
            "/api/student/learning-profile",
            headers={"Authorization": f"Bearer {token}", "Content-Type": "application/json"},
            data=json.dumps({"skill_level": "INTERMEDIATE", "preferred_subjects": ["Cloud Systems"]})
        )
        self.assertEqual(res.status_code, 200)
        data = res.get_json()
        self.assertEqual(data["allocation"]["status"], "UNASSIGNED")

        # Restore mentor capacities
        self.cursor.execute("UPDATE mentor_profiles SET capacity = 10")
        self.conn.commit()

if __name__ == "__main__":
    unittest.main()
