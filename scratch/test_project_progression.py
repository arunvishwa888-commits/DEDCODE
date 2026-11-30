import requests
import json
import time

BASE_URL = "http://localhost:5050"

def test_progression():
    print("=== STARTING DEDCODE PROJECT-BASED LEARNING PROGRESSION TEST ===")
    
    # 1. Register new student
    email = f"student_prog_{int(time.time())}@dedcode.ai"
    reg_res = requests.post(f"{BASE_URL}/api/auth/register", json={
        "name": "Project Flow Tester",
        "email": email,
        "password": "password123",
        "course_slug": "applied-machine-learning"
    })
    assert reg_res.status_code == 200, f"Registration failed: {reg_res.text}"
    token = reg_res.json()["token"]
    headers = {"Authorization": f"Bearer {token}"}
    print("1. Student registered successfully & enrolled in Applied Machine Learning.")

    # 2. Check initial projects list (0 modules completed -> ALL projects locked)
    proj_res = requests.get(f"{BASE_URL}/api/student/projects", headers=headers)
    assert proj_res.status_code == 200
    projects = proj_res.json()["projects"]
    assert len(projects) == 5, f"Expected 5 projects, got {len(projects)}"
    
    print("Initial Project Lock Status:")
    for p in projects:
        print(f"  - Project 0{p['project_number']}: {p['title']} -> Status: {p['status']} (Unlocked: {p['is_unlocked']})")
        assert not p['is_unlocked'], f"Project 0{p['project_number']} should be locked initially!"

    # 3. Complete Module 01
    m1_res = requests.post(f"{BASE_URL}/api/modules/m01/submit-assessment", headers=headers, json={"score": 100})
    assert m1_res.status_code == 200
    print("2. Module 01 completed with score 100%.")

    # Check projects list after Module 01 (Project 01 should still be locked because Module 02 is required!)
    proj_res2 = requests.get(f"{BASE_URL}/api/student/projects", headers=headers)
    p1_after_m1 = proj_res2.json()["projects"][0]
    assert not p1_after_m1['is_unlocked'], "Project 01 should be locked when only Module 01 is completed!"
    print("   Verified: Project 01 remains LOCKED after Module 01 (Module 02 still pending).")

    # 4. Complete Module 02
    m2_res = requests.post(f"{BASE_URL}/api/modules/m02/submit-assessment", headers=headers, json={"score": 100})
    assert m2_res.status_code == 200
    m2_data = m2_res.json()
    assert m2_data.get("project_unlocked") is not None, "Expected project_unlocked payload in response!"
    print(f"3. Module 02 completed! Project Unlocked Event Received: {m2_data['project_unlocked']}")

    # Check projects list after Module 02 (Project 01 should now be UNLOCKED!)
    proj_res3 = requests.get(f"{BASE_URL}/api/student/projects", headers=headers)
    p1 = proj_res3.json()["projects"][0]
    p2 = proj_res3.json()["projects"][1]
    assert p1['is_unlocked'], "Project 01 must be UNLOCKED after completing Modules 01 & 02!"
    assert not p2['is_unlocked'], "Project 02 must still be LOCKED (requires Modules 03 & 04)!"
    print(f"   Verified: Project 01 Status -> {p1['status']} (Unlocked: {p1['is_unlocked']})")

    # 5. Open Project 01 detail & Submit Project 01 Code
    p1_detail = requests.get(f"{BASE_URL}/api/student/projects/{p1['id']}", headers=headers).json()
    assert p1_detail["project"]["is_unlocked"], "Project 01 detail should reflect unlocked state!"
    
    sub1_res = requests.post(f"{BASE_URL}/api/projects/submit", headers=headers, json={
        "project_id": p1['id'],
        "code": "import numpy as np\ndef clean_data(X):\n    return (X - np.nanmean(X, axis=0)) / np.nanstd(X)\n"
    })
    assert sub1_res.status_code == 200
    print(f"4. Project 01 submitted! Score: {sub1_res.json()['score']}%, Passed: {sub1_res.json()['passed']}")

    # 6. Complete Modules 03 & 04
    requests.post(f"{BASE_URL}/api/modules/m03/submit-assessment", headers=headers, json={"score": 100})
    m4_res = requests.post(f"{BASE_URL}/api/modules/m04/submit-assessment", headers=headers, json={"score": 100})
    assert m4_res.json().get("project_unlocked") is not None
    print(f"5. Modules 03 & 04 completed! Project Unlocked Event Received for Project 02.")

    # 7. Verify Project 02 detail incorporates previous project code
    p2_id = proj_res3.json()["projects"][1]["id"]
    p2_detail = requests.get(f"{BASE_URL}/api/student/projects/{p2_id}", headers=headers).json()
    assert p2_detail["project"]["is_unlocked"]
    assert p2_detail["previous_project_code"] is not None, "Project 02 must incorporate Project 01 submission code!"
    print(f"   Verified: Project 02 builds upon previous project code:\n'{p2_detail['previous_project_code'][:60]}...'")

    # 8. Complete remaining modules 05-10
    for m_num in ["m05", "m06", "m07", "m08", "m09", "m10"]:
        requests.post(f"{BASE_URL}/api/modules/{m_num}/submit-assessment", headers=headers, json={"score": 100})
    print("6. Completed Modules 05 through 10.")

    # 9. Verify ALL projects are now UNLOCKED up to Final Integrated Capstone
    final_proj_res = requests.get(f"{BASE_URL}/api/student/projects", headers=headers).json()
    print("\nFinal Projects Progression Summary:")
    for p in final_proj_res["projects"]:
        print(f"  - Project 0{p['project_number']}: {p['title']} -> Status: {p['status']} (Unlocked: {p['is_unlocked']})")
        assert p['is_unlocked'], f"Project 0{p['project_number']} should be unlocked after all modules completed!"

    print("\n✅ ALL PROJECT-BASED PROGRESSION TESTS PASSED SUCCESSFULLY!")

if __name__ == "__main__":
    test_progression()
