import requests
import json

BASE_URL = "http://localhost:5050"

def test_course_learning_flow():
    # 1. Register test student
    reg_data = {
        "name": "Test Learner",
        "email": "learner_test@dedcode.ai",
        "password": "password123",
        "course_slug": "applied-machine-learning"
    }
    resp = requests.post(f"{BASE_URL}/api/auth/register", json=reg_data)
    if resp.status_code == 200:
        token = resp.json()["token"]
    else:
        # Try login
        login_resp = requests.post(f"{BASE_URL}/api/auth/login", json={"email": reg_data["email"], "password": reg_data["password"]})
        assert login_resp.status_code == 200, f"Login failed: {login_resp.text}"
        token = login_resp.json()["token"]

    headers = {"Authorization": f"Bearer {token}"}

    # 2. Get Module Detail for Module 01
    mod_resp = requests.get(f"{BASE_URL}/api/courses/applied-machine-learning/modules/m01", headers=headers)
    assert mod_resp.status_code == 200, f"Get module failed: {mod_resp.text}"
    mod_data = mod_resp.json()

    module = mod_data["module"]
    questions = mod_data["questions"]
    course_modules = mod_data["course_modules"]

    print("Module Title:", module["title"])
    print("Content preview:", module["content"][:100] if module.get("content") else "NONE")
    assert module.get("content"), "Module content must NOT be empty!"
    print("Questions count:", len(questions))
    assert len(questions) >= 3, "Module must have at least 3 assessment questions!"

    # Verify security: answer and explanation must NOT leak in GET request!
    for q in questions:
        assert "answer" not in q, f"SECURITY ERROR: Answer leaked in GET response: {q}"
        assert "explanation" not in q, f"SECURITY ERROR: Explanation leaked in GET response: {q}"

    print("✓ Answer sanitization check passed! No correct answers leaked.")

    # 3. Submit failing quiz (< 70%)
    fail_answers = {
        "1": "Wrong option A",
        "2": "Wrong option B",
        "3": "Wrong option C"
    }
    fail_resp = requests.post(f"{BASE_URL}/api/modules/m01/submit-assessment", headers=headers, json={"answers": fail_answers})
    assert fail_resp.status_code == 200
    fail_res = fail_resp.json()
    print("Failing Submission Result:", fail_res["score"], "% Passed:", fail_res["passed"], "Credits Awarded:", fail_res["credits_awarded"])
    assert fail_res["passed"] is False, "Score < 70% must NOT pass!"
    assert fail_res["credits_awarded"] == 0, "Failing submission must NOT award credits!"

    # 4. Fetch canonical answers directly from DB to submit passing quiz
    import sqlite3
    conn = sqlite3.connect("backend/learndebt.db")
    cursor = conn.cursor()
    cursor.execute("SELECT questions_json FROM assessments WHERE module_id = ?", (module["id"],))
    raw_q = json.loads(cursor.fetchone()[0])
    conn.close()

    pass_answers = {}
    for idx, q in enumerate(raw_q):
        pass_answers[str(q.get("id", idx + 1))] = q["answer"]

    pass_resp = requests.post(f"{BASE_URL}/api/modules/m01/submit-assessment", headers=headers, json={"answers": pass_answers})
    assert pass_resp.status_code == 200
    pass_res = pass_resp.json()
    print("Passing Submission Result:", pass_res["score"], "% Passed:", pass_res["passed"], "Credits Awarded:", pass_res["credits_awarded"])
    assert pass_res["passed"] is True, "Score 100% MUST pass!"
    assert pass_res["credits_awarded"] == 3, "Passing submission MUST award +3 credits!"

    # 5. Verify Idempotency on re-submission
    repass_resp = requests.post(f"{BASE_URL}/api/modules/m01/submit-assessment", headers=headers, json={"answers": pass_answers})
    repass_res = repass_resp.json()
    assert repass_res["credits_awarded"] == 0, "Re-submitting completed module must award 0 additional credits (idempotent)!"

    # 6. Verify Module 02 is now unlocked!
    mod2_resp = requests.get(f"{BASE_URL}/api/courses/applied-machine-learning/modules/m02", headers=headers)
    assert mod2_resp.status_code == 200
    m2_data = mod2_resp.json()
    m2_modules = m2_data["course_modules"]
    m2_info = next(m for m in m2_modules if m["order_index"] == 2)
    print("Module 02 Unlock Status:", m2_info["is_unlocked"])
    assert m2_info["is_unlocked"] is True, "Module 02 MUST be unlocked after Module 01 is passed!"

    print("\nALL VERIFICATION TESTS PASSED SUCCESSFULLY! 🎉")

if __name__ == "__main__":
    test_course_learning_flow()
