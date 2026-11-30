import requests
import json

BASE_URL = "http://localhost:5050"

def test_google_oauth_system():
    session = requests.Session()
    
    print("\n--- 1. TESTING GOOGLE OAUTH CONFIGURATION STATUS ---")
    status_resp = session.get(f"{BASE_URL}/api/auth/google/status")
    print("Status endpoint code:", status_resp.status_code)
    status_data = status_resp.json()
    print("Status Data:", status_data)
    assert status_resp.status_code == 200
    assert "redirect_uri" in status_data

    print("\n--- 2. TESTING GOOGLE OAUTH PLACEHOLDER / UNCONFIGURED CLIENT ID ERROR HANDLING ---")
    login_err_resp = session.get(f"{BASE_URL}/api/auth/google/login", allow_redirects=False)
    print("Login code with placeholder env:", login_err_resp.status_code)
    print("Error Redirect Location:", login_err_resp.headers.get("Location"))
    assert login_err_resp.status_code == 302
    assert "Google%20OAuth%20is%20not%20configured" in login_err_resp.headers.get("Location") or "login?error=" in login_err_resp.headers.get("Location")

    print("\n--- 3. TESTING NEW GOOGLE USER AUTHENTICATION & PROFILE CREATION ---")
    test_email = "new_google_student@dedcode.ai"
    test_sub = "google_sub_123456789"
    test_name = "Google Student One"
    test_picture = "https://lh3.googleusercontent.com/a/default-user-pic"

    verify_resp1 = session.post(f"{BASE_URL}/api/auth/google/verify", json={
        "email": test_email,
        "name": test_name,
        "sub": test_sub,
        "picture": test_picture
    })
    print("Verify Status Code 1:", verify_resp1.status_code)
    data1 = verify_resp1.json()
    print("Verify Result 1:", data1)
    assert verify_resp1.status_code == 200
    assert "token" in data1
    assert data1["user"]["email"] == test_email
    assert data1["user"]["auth_provider"] == "GOOGLE"

    print("\n--- 4. TESTING REPEATED GOOGLE LOGIN (NO DUPLICATE ACCOUNT CREATION) ---")
    verify_resp2 = session.post(f"{BASE_URL}/api/auth/google/verify", json={
        "email": test_email,
        "name": test_name,
        "sub": test_sub,
        "picture": test_picture
    })
    print("Verify Status Code 2:", verify_resp2.status_code)
    data2 = verify_resp2.json()
    print("Verify Result 2:", data2)
    assert verify_resp2.status_code == 200
    assert data2["user"]["id"] == data1["user"]["id"], "User IDs must match (no duplicate user created!)"

    print("\n--- 5. TESTING LINKING GOOGLE OAUTH TO EXISTING EMAIL USER ---")
    # First create password user
    pass_email = "existing_email_user@dedcode.ai"
    pass_resp = session.post(f"{BASE_URL}/api/auth/register", json={
        "name": "Existing Email User",
        "email": pass_email,
        "password": "Password123!"
    })
    print("Existing user registration status:", pass_resp.status_code)

    # Now login via Google with same email
    link_resp = session.post(f"{BASE_URL}/api/auth/google/verify", json={
        "email": pass_email,
        "name": "Existing Email User",
        "sub": "google_sub_987654321",
        "picture": test_picture
    })
    print("Google Account Link Status Code:", link_resp.status_code)
    link_data = link_resp.json()
    print("Linked User Result:", link_data)
    assert link_resp.status_code == 200
    assert link_data["user"]["email"] == pass_email
    assert link_data["user"]["auth_provider"] == "GOOGLE"

    print("\n--- 6. TESTING USER CANCELLATION AND INVALID CALLBACK HANDLING ---")
    cancel_resp = session.get(f"{BASE_URL}/api/auth/google/callback?error=access_denied", allow_redirects=False)
    print("Cancellation Callback Status:", cancel_resp.status_code)
    print("Cancellation Redirect Location:", cancel_resp.headers.get("Location"))
    assert cancel_resp.status_code == 302
    assert "Google%20sign-in%20was%20cancelled" in cancel_resp.headers.get("Location") or "cancelled" in cancel_resp.headers.get("Location")

    invalid_resp = session.get(f"{BASE_URL}/api/auth/google/callback", allow_redirects=False)
    print("Invalid Callback Status:", invalid_resp.status_code)
    print("Invalid Callback Redirect Location:", invalid_resp.headers.get("Location"))
    assert invalid_resp.status_code == 302

    print("\nSUCCESS: All Google OAuth API & Database Integration Tests Passed!")

if __name__ == "__main__":
    test_google_oauth_system()
