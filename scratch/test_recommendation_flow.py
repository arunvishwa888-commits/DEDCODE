import requests
import json

BASE_URL = "http://localhost:5050"

def test_full_flow():
    session = requests.Session()
    
    print("1. Testing GET /api/courses (Public catalog check)...")
    res = session.get(f"{BASE_URL}/api/courses")
    print(f"Status: {res.status_code}")
    data = res.json()
    courses = data.get("courses", data) if isinstance(data, dict) else data
    print(f"Retrieved {len(courses)} courses.")
    assert len(courses) >= 4, f"Expected at least 4 courses, got {len(courses)}"
    for c in courses:
        print(f"  - [{c['slug']}] {c['title']} ({c.get('difficulty') or c.get('level')})")

    print("\n2. Testing POST /api/courses/recommendations (Questionnaire submission)...")
    quiz_payload = {
        "course_interests": ["Machine Learning", "Python Programming"],
        "skills": [{"name": "Python", "level": "BEGINNER"}, {"name": "SQL", "level": "BEGINNER"}],
        "primary_career": "Machine Learning Engineer",
        "secondary_careers": ["Data Scientist"],
        "coding_languages": ["Python", "SQL"],
        "experience_level": "Beginner",
        "learning_preferences": ["MODERATE", "PROJECT_BASED"],
        "learning_goal": "Build real projects & transition to AI/ML career"
    }

    res = session.post(f"{BASE_URL}/api/courses/recommendations", json=quiz_payload)
    print(f"Status: {res.status_code}")
    data = res.json()
    recs = data.get("recommendations", [])
    path = data.get("ordered_learning_path", [])
    print(f"Generated {len(recs)} scored recommendations & {len(path)} ordered learning path steps.")
    assert len(recs) > 0, "Recommendations list is empty!"
    assert len(path) > 0, "Ordered learning path is empty!"
    
    print("\nScored Recommendations:")
    for r in recs:
        print(f"  - [{r['match_pct']}% Match] {r['title']} (Reason: {r['reason'][:60]}...)")
    
    print("\nOrdered Learning Path:")
    for step in path:
        print(f"  - Step 0{step['step']}: {step['title']} ({step['badge']}) - {step['reason'][:60]}...")

    print("\n3. Testing GET /api/courses/applied-machine-learning/modules/1 (Module Content & Quiz)...")
    res = session.get(f"{BASE_URL}/api/courses/applied-machine-learning/modules/1")
    print(f"Status: {res.status_code}")
    mod_data = res.json()
    course = mod_data.get("course")
    module = mod_data.get("module")
    video = mod_data.get("video")
    questions = mod_data.get("questions")
    
    print(f"Course: {course['title']}")
    print(f"Module: {module['title']}")
    print(f"Video Professor: {video.get('professor') if video else 'None'}")
    print(f"Questions Count: {len(questions)}")
    assert len(questions) > 0, "No questions found for module 1!"
    print(f"First Question: {questions[0]['question']}")

    print("\n4. Testing Student Login & Module Assessment Submission...")
    login_res = session.post(f"{BASE_URL}/api/auth/login", json={"email": "yogesh@dedcode.ai", "password": "password123", "role_requirement": "STUDENT"})
    print(f"Login Status: {login_res.status_code}")
    login_data = login_res.json()
    token = login_data.get("token")
    assert token is not None, "Student login failed!"

    headers = {"Authorization": f"Bearer {token}"}
    
    # Submit assessment answers (canonical question answers for Module 1)
    answers = {
        "1": "Continuous block of memory allocated in C",
        "2": "SIMD CPU vectorization instructions",
        "3": "arr.reshape(3, 4)"
    }
    
    sub_res = session.post(f"{BASE_URL}/api/modules/1/submit-assessment", json={"answers": answers}, headers=headers)
    print(f"Assessment Status: {sub_res.status_code}")
    sub_data = sub_res.json()
    print(f"Score: {sub_data.get('score')}%, Passed: {sub_data.get('passed')}, Credits Awarded: +{sub_data.get('credits_awarded')}, Total Credits: {sub_data.get('total_credits')}")
    assert sub_data.get("score") == 100, f"Expected 100% score, got {sub_data.get('score')}"

    print("\n5. Testing Credit Summary Endpoint...")
    cred_res = session.get(f"{BASE_URL}/api/student/credits", headers=headers)
    print(f"Credits Status: {cred_res.status_code}")
    cred_data = cred_res.json()
    print(f"Credit Balance: {cred_data.get('credit_balance')}, Discount Pct: {cred_data.get('discount_percentage')}%, Next Tier: {cred_data.get('credits_to_next_tier')}")

    print("\n✅ ALL TESTS PASSED SUCCESSFULLY!")

if __name__ == "__main__":
    test_full_flow()
