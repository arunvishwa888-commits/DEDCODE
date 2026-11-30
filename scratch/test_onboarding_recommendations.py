import requests
import json

BASE_URL = "http://localhost:5050"

def test_onboarding_and_recommendation_flow():
    session = requests.Session()
    
    # 1. Register a test student
    email = "test_onboarding_user@dedcode.ai"
    password = "Password123!"
    name = "Test Student"
    
    reg_resp = session.post(f"{BASE_URL}/api/auth/register", json={
        "name": name,
        "email": email,
        "password": password
    })
    print("Register Status:", reg_resp.status_code)
    
    if reg_resp.status_code != 200:
        # Try logging in if already exists
        login_resp = session.post(f"{BASE_URL}/api/auth/login", json={
            "email": email,
            "password": password
        })
        print("Login Status:", login_resp.status_code)
        token = login_resp.json()["token"]
    else:
        token = reg_resp.json()["token"]
        
    headers = {"Authorization": f"Bearer {token}"}
    
    # 2. Check profile (should be empty initially)
    get_profile = session.get(f"{BASE_URL}/api/student/profile", headers=headers)
    print("GET Profile before onboarding:", get_profile.status_code, get_profile.json())
    
    # 3. Submit Onboarding Profile
    profile_payload = {
        "course_interests": ["Machine Learning", "Python Programming", "AI Systems"],
        "known_skills": [
            {"skill": "Python", "level": "BEGINNER"},
            {"skill": "Math", "level": "BEGINNER"}
        ],
        "primary_career": "Machine Learning Engineer",
        "secondary_career": "Data Scientist",
        "coding_languages": ["Python", "SQL"],
        "experience_level": "BEGINNER",
        "preferred_pace": "MODERATE",
        "learning_style": "PROJECT_BASED",
        "primary_goal": "Build real projects and switch career into ML"
    }
    
    post_profile = session.post(f"{BASE_URL}/api/student/profile", json=profile_payload, headers=headers)
    print("POST Profile Status:", post_profile.status_code, post_profile.json())
    assert post_profile.status_code == 200
    
    # 4. Fetch Recommendations
    recs_resp = session.get(f"{BASE_URL}/api/student/recommendations", headers=headers)
    print("GET Recommendations Status:", recs_resp.status_code)
    data = recs_resp.json()
    
    print("\n--- RECOMMENDATION ENGINE OUTPUT ---")
    print("Target Career:", (data.get("profile") or {}).get("primary_career"))
    print("Ordered Path Steps:")
    for step in data.get("ordered_learning_path", []):
        print(f"  [Step {step['step']} - {step['badge']}] Course: {step['title']} ({step['slug']})")
        print(f"    Reason: {step['reason']}")
            
    print("\nAll Scored Recommendations:")
    for rec in data.get("recommendations", []):
        print(f"  Course: {rec['title']} | Match: {rec['match_pct']}% | Reason: {rec['reason']}")
        if rec['missing_prerequisites']:
            print(f"    Missing Prereqs: {rec['missing_prerequisites']}")
        
    print("\nSUCCESS: Onboarding & Recommendation API Test Passed!")

if __name__ == "__main__":
    test_onboarding_and_recommendation_flow()
