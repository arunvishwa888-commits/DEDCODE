import os
import sqlite3
import json
import unittest
from backend.database import DB_PATH, init_db
from backend.app import app, get_db_connection, award_module_completion_credits, get_user_credit_summary

class TestCourseCreditSystem(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        init_db()
        cls.client = app.test_client()

    def setUp(self):
        self.conn = get_db_connection()
        self.cursor = self.conn.cursor()
        
        # Create a clean test user
        self.cursor.execute("DELETE FROM users WHERE email = 'credittest@dedcode.ai'")
        self.cursor.execute("""
        INSERT INTO users (email, password_hash, name, role, credit_balance)
        VALUES ('credittest@dedcode.ai', 'testpass', 'Credit Test Student', 'STUDENT', 0)
        """)
        self.user_id = self.cursor.lastrowid
        self.conn.commit()

    def tearDown(self):
        self.cursor.execute("DELETE FROM credit_transactions WHERE user_id = ?", (self.user_id,))
        self.cursor.execute("DELETE FROM enrollments WHERE user_id = ?", (self.user_id,))
        self.cursor.execute("DELETE FROM users WHERE id = ?", (self.user_id,))
        self.conn.commit()
        self.conn.close()

    def test_1_module_completion_credit_award(self):
        """1 completed module = 3 credits, idempotent award"""
        awarded, balance = award_module_completion_credits(self.conn, self.user_id, module_id=99901, course_id=1, module_title="Test Module 1")
        self.assertEqual(awarded, 3)
        self.assertEqual(balance, 3)

        # Re-submitting same module should award 0 credits
        awarded_retry, balance_retry = award_module_completion_credits(self.conn, self.user_id, module_id=99901, course_id=1, module_title="Test Module 1")
        self.assertEqual(awarded_retry, 0)
        self.assertEqual(balance_retry, 3)

        # Completing a second module should award +3 credits (total 6)
        awarded_m2, balance_m2 = award_module_completion_credits(self.conn, self.user_id, module_id=99902, course_id=1, module_title="Test Module 2")
        self.assertEqual(awarded_m2, 3)
        self.assertEqual(balance_m2, 6)

    def test_2_credit_discount_tiers_and_caps(self):
        """100 credits = 1%, 500 = 5%, 1000 = 10% max cap"""
        # Test 50 credits (0%)
        self.cursor.execute("UPDATE users SET credit_balance = 50 WHERE id = ?", (self.user_id,))
        self.conn.commit()
        summary = get_user_credit_summary(self.conn, self.user_id)
        self.assertEqual(summary["discount_percentage"], 0)
        self.assertEqual(summary["credits_needed_for_next_tier"], 50)

        # Test 500 credits (5%)
        self.cursor.execute("UPDATE users SET credit_balance = 500 WHERE id = ?", (self.user_id,))
        self.conn.commit()
        summary_500 = get_user_credit_summary(self.conn, self.user_id)
        self.assertEqual(summary_500["discount_percentage"], 5)
        self.assertEqual(summary_500["credits_needed_for_next_tier"], 100)

        # Test 1200 credits (Capped at 10%)
        self.cursor.execute("UPDATE users SET credit_balance = 1200 WHERE id = ?", (self.user_id,))
        self.conn.commit()
        summary_1200 = get_user_credit_summary(self.conn, self.user_id)
        self.assertEqual(summary_1200["discount_percentage"], 10)
        self.assertTrue(summary_1200["max_tier_reached"])

    def test_3_checkout_calculation_and_redemption(self):
        """Checkout dynamically applies discount to canonical price and deducts credits atomically"""
        # Set user balance to 500 credits (5% discount)
        self.cursor.execute("UPDATE users SET credit_balance = 500 WHERE id = ?", (self.user_id,))
        self.conn.commit()

        # Set course price to 2000
        self.cursor.execute("UPDATE courses SET price_inr = 2000 WHERE id = 1")
        self.conn.commit()

        import jwt
        token = jwt.encode({
            "user_id": self.user_id,
            "email": "credittest@dedcode.ai",
            "role": "STUDENT"
        }, app.config["SECRET_KEY"], algorithm="HS256")
        headers = {"Authorization": f"Bearer {token}"}

        # 1. Calculate checkout price with credits
        res_calc = self.client.post("/api/checkout/calculate", json={
            "course_id": 1,
            "use_credits": True
        }, headers=headers)
        self.assertEqual(res_calc.status_code, 200)
        calc_data = res_calc.get_json()
        self.assertEqual(calc_data["original_price"], 2000)
        self.assertEqual(calc_data["discount_percentage"], 5)
        self.assertEqual(calc_data["discount_amount"], 100)
        self.assertEqual(calc_data["final_price"], 1900)
        self.assertEqual(calc_data["credits_to_deduct"], 500)

        # 2. Process checkout with credits
        res_proc = self.client.post("/api/checkout/process", json={
            "course_id": 1,
            "use_credits": True,
            "payment_method": "MOCK_CARD"
        }, headers=headers)
        self.assertEqual(res_proc.status_code, 200)
        proc_data = res_proc.get_json()
        self.assertEqual(proc_data["final_price"], 1900)
        self.assertEqual(proc_data["credits_deducted"], 500)
        self.assertEqual(proc_data["remaining_credits"], 0)

        # Verify DB updated
        self.cursor.execute("SELECT credit_balance FROM users WHERE id = ?", (self.user_id,))
        bal = self.cursor.fetchone()["credit_balance"]
        self.assertEqual(bal, 0)

        # Verify transaction logged
        self.cursor.execute("SELECT * FROM credit_transactions WHERE user_id = ? AND type = 'COURSE_REDEMPTION'", (self.user_id,))
        txn = self.cursor.fetchone()
        self.assertIsNotNone(txn)
        self.assertEqual(txn["amount"], -500)

    def test_4_refund_reversal(self):
        """Refunding course reverses credit deduction idempotently"""
        # User redeemed 500 credits
        self.cursor.execute("UPDATE users SET credit_balance = 0 WHERE id = ?", (self.user_id,))
        self.cursor.execute("""
        INSERT INTO credit_transactions (user_id, course_id, amount, type, description)
        VALUES (?, 1, -500, 'COURSE_REDEMPTION', 'Redeemed 500 credits for 5% discount')
        """, (self.user_id,))
        self.cursor.execute("""
        INSERT INTO enrollments (user_id, course_id, status) VALUES (?, 1, 'ACTIVE')
        """, (self.user_id,))
        self.conn.commit()

        import jwt
        token = jwt.encode({
            "user_id": self.user_id,
            "email": "credittest@dedcode.ai",
            "role": "STUDENT"
        }, app.config["SECRET_KEY"], algorithm="HS256")
        headers = {"Authorization": f"Bearer {token}"}

        res_ref = self.client.post("/api/checkout/refund", json={
            "user_id": self.user_id,
            "course_id": 1
        }, headers=headers)
        self.assertEqual(res_ref.status_code, 200)
        ref_data = res_ref.get_json()
        self.assertEqual(ref_data["credits_refunded"], 500)
        self.assertEqual(ref_data["current_credit_balance"], 500)

if __name__ == "__main__":
    unittest.main()
