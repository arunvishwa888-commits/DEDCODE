import requests
import json

BASE_URL = "http://localhost:5050"

def test_unified_login_flow():
    print("=== STARTING DEDCODE UNIFIED LOGIN & ROLE PROTECTION ACCEPTANCE TEST ===")

    # 1. Test Admin Authentication via Unified Endpoint
    admin_login_res = requests.post(f"{BASE_URL}/api/auth/login", json={
        "email": "admin@dedcode.ai",
        "password": "admin123",
        "role_requirement": "ADMIN"
    })
    assert admin_login_res.status_code == 200, f"Admin login failed: {admin_login_res.text}"
    admin_data = admin_login_res.json()
    assert admin_data["user"]["role"] == "ADMIN", f"Expected role ADMIN, got {admin_data['user']['role']}"
    assert admin_data["redirect"] == "/admin/dashboard"
    admin_token = admin_data["token"]
    print(f"1. Admin Authentication Passed via /api/auth/login: Role = {admin_data['user']['role']} | Redirect = {admin_data['redirect']}")

    # 2. Test Student Registration & Authentication via Unified Endpoint
    student_email = "test_unified_student@dedcode.ai"
    requests.post(f"{BASE_URL}/api/auth/register", json={
        "name": "Test Unified Student",
        "email": student_email,
        "password": "studentpassword123"
    })

    student_login_res = requests.post(f"{BASE_URL}/api/auth/login", json={
        "email": student_email,
        "password": "studentpassword123",
        "role_requirement": "STUDENT"
    })
    assert student_login_res.status_code == 200, f"Student login failed: {student_login_res.text}"
    student_data = student_login_res.json()
    assert student_data["user"]["role"] == "STUDENT"
    assert student_data["redirect"] == "/student/dashboard"
    student_token = student_data["token"]
    print(f"2. Student Authentication Passed via /api/auth/login: Role = {student_data['user']['role']} | Redirect = {student_data['redirect']}")

    # 3. Test Role Protection (Student account attempting Admin mode returns HTTP 403)
    role_mismatch_res = requests.post(f"{BASE_URL}/api/auth/login", json={
        "email": student_email,
        "password": "studentpassword123",
        "role_requirement": "ADMIN"
    })
    assert role_mismatch_res.status_code == 403, f"Expected 403 on role mismatch, got {role_mismatch_res.status_code}: {role_mismatch_res.text}"
    print(f"3. Role Requirement Protection Verified: Student attempting Admin mode received HTTP 403.")

    # 4. Test Backend Role Enforcement on Protected Admin API
    unauth_api_res = requests.get(f"{BASE_URL}/api/admin/courses", headers={"Authorization": f"Bearer {student_token}"})
    assert unauth_api_res.status_code == 401 or unauth_api_res.status_code == 403, f"Expected 401/403 for student on admin API, got {unauth_api_res.status_code}"
    print(f"4. Backend API Role Protection Verified: Student token rejected on /api/admin/courses.")

    # 5. Test Authorized Admin Access to Protected Admin API
    auth_admin_api_res = requests.get(f"{BASE_URL}/api/admin/courses", headers={"Authorization": f"Bearer {admin_token}"})
    assert auth_admin_api_res.status_code == 200, f"Failed admin API access: {auth_admin_api_res.text}"
    print(f"5. Authorized Admin API Access Verified: Admin token returned {len(auth_admin_api_res.json()['courses'])} courses.")

    print("\n==================================================")
    print("✅ ACCEPTANCE TEST PASSED: UNIFIED LOGIN & ROLE PROTECTION VERIFIED SUCCESSFULLY!")
    print("==================================================")

if __name__ == "__main__":
    test_unified_login_flow()
