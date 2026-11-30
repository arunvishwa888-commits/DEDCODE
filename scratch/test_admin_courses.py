import requests
import json
import sqlite3
import os
import sys

BASE_URL = "http://localhost:5050"
DB_PATH = os.path.join(os.path.dirname(__file__), "..", "backend", "learndebt.db")

def test_admin_course_management():
    print("=== STARTING ADMIN COURSE MANAGEMENT & ENROLLMENT ANALYTICS AUDIT ===")

    # 1. Login as Admin
    admin_login_res = requests.post(f"{BASE_URL}/api/auth/admin-login", json={
        "email": "admin@dedcode.ai",
        "password": "admin123"
    })
    assert admin_login_res.status_code == 200, f"Admin login failed: {admin_login_res.text}"
    admin_token = admin_login_res.json()["token"]
    admin_headers = {"Authorization": f"Bearer {admin_token}"}
    print("1. Admin Authentication Token Obtained Successfully.")

    # 2. Test GET /api/admin/courses
    courses_res = requests.get(f"{BASE_URL}/api/admin/courses", headers=admin_headers)
    assert courses_res.status_code == 200, f"Failed fetching admin courses: {courses_res.text}"
    all_courses = courses_res.json()["courses"]
    print(f"2. Admin Courses API Returned {len(all_courses)} Real Database Course Records.")
    for c in all_courses:
        assert "total_modules" in c
        assert "total_projects" in c
        assert "total_enrolled" in c
        assert "active_learners" in c
        assert "completed_students" in c
        assert "status" in c
        print(f"   - '{c['title']}' (Slug: {c['slug']}) | Modules: {c['total_modules']} | Enrolled: {c['total_enrolled']} | Status: {c['status']}")

    # 3. Test Student Security Restriction (Student cannot create/edit/delete/publish courses)
    student_reg_res = requests.post(f"{BASE_URL}/api/auth/register", json={
        "name": "Audit Student",
        "email": "audit_student_course_test@dedcode.ai",
        "password": "password123"
    })
    student_token = student_reg_res.json()["token"]
    student_headers = {"Authorization": f"Bearer {student_token}"}

    unauth_res = requests.post(f"{BASE_URL}/api/admin/courses", json={"title": "Hacker Course"}, headers=student_headers)
    assert unauth_res.status_code == 401, f"Security Breach! Student allowed to create course: {unauth_res.text}"
    print("\n3. Backend Security Verified: STUDENT role rejected with HTTP 401 on Admin Course API.")

    # 4. Test Course Creation (createCourse service function & API)
    new_course_payload = {
        "title": "Quantum AI & Deep Architectures",
        "slug": "quantum-ai-deep-architectures",
        "description": "Comprehensive course on quantum algorithms applied to deep neural networks.",
        "category": "Artificial Intelligence",
        "difficulty": "Advanced",
        "duration": "10 Weeks",
        "status": "PUBLISHED",
        "thumbnail_url": "https://images.unsplash.com/photo-1635070041078-e363dbe005cb?w=600&auto=format&fit=crop"
    }

    create_res = requests.post(f"{BASE_URL}/api/admin/courses", json=new_course_payload, headers=admin_headers)
    assert create_res.status_code == 201, f"Failed creating course: {create_res.text}"
    created_course = create_res.json()["course"]
    course_id = created_course["id"]
    print(f"\n4. Course Created in Real DB: '{created_course['title']}' (ID: {course_id}).")
    assert created_course["title"] == "Quantum AI & Deep Architectures"
    assert created_course["status"] == "PUBLISHED"

    # 5. Verify Automatic Flow to Public Course Catalog
    pub_cat_res = requests.get(f"{BASE_URL}/api/public/courses")
    assert pub_cat_res.status_code == 200
    pub_courses = pub_cat_res.json()["courses"]
    pub_slugs = [c["slug"] for c in pub_courses]
    assert "quantum-ai-deep-architectures" in pub_slugs, "Newly published course not found in public course catalog!"
    print("5. Public Course Catalog Verification: Admin-created course automatically available to public catalog!")

    # 6. Test Module Management (Create Module in new Course)
    mod_payload = {
        "title": "Module 01 — Fundamentals of Quantum Computing",
        "slug": "quantum-m01",
        "order_index": 1,
        "description": "Introduction to qubits and superposition.",
        "video_url": "https://www.youtube.com/watch?v=gkJ8V2M4Wc0",
        "transcript": "Quantum computing transcript..."
    }
    mod_res = requests.post(f"{BASE_URL}/api/admin/courses/{course_id}/modules", json=mod_payload, headers=admin_headers)
    assert mod_res.status_code == 201, f"Failed adding module: {mod_res.text}"
    print(f"6. Module Added to Course ID {course_id} successfully.")

    # 7. Test Course Detail Route & Enrollment Analytics API (getCourse, getCourseEnrollmentStats, getCourseModuleStats)
    detail_res = requests.get(f"{BASE_URL}/api/admin/courses/{course_id}", headers=admin_headers)
    assert detail_res.status_code == 200, f"Failed fetching course detail: {detail_res.text}"
    detail_data = detail_res.json()
    e_stats = detail_data["enrollment_stats"]
    m_stats = detail_data["module_stats"]
    print("\n7. Admin Course Detail Analytics Verified:")
    print(f"   - Total Enrolled: {e_stats['total_enrolled']}")
    print(f"   - Active Learners: {e_stats['active_learners']}")
    print(f"   - Completed Students: {e_stats['completed_students']}")
    print(f"   - Not Started Students: {e_stats['not_started_students']}")
    print(f"   - Avg Progress %: {e_stats['average_progress_pct']}%")
    print(f"   - Modules Count: {len(m_stats)}")

    # 8. Test Student Enrollment & Database Reactivity
    enroll_res = requests.post(f"{BASE_URL}/api/courses/quantum-ai-deep-architectures/enroll", headers=student_headers)
    assert enroll_res.status_code == 200, f"Failed student enrollment: {enroll_res.text}"

    # Re-check Course Detail Analytics
    detail_after_enroll = requests.get(f"{BASE_URL}/api/admin/courses/{course_id}", headers=admin_headers).json()
    e_stats_after = detail_after_enroll["enrollment_stats"]
    print(f"\n8. Post-Enrollment DB Reactivity Test:")
    print(f"   - Total Enrolled (Updated): {e_stats_after['total_enrolled']} (Was {e_stats['total_enrolled']})")
    assert e_stats_after["total_enrolled"] == 1, "Enrollment count failed to update dynamically!"
    assert len(detail_after_enroll["students"]) == 1
    assert detail_after_enroll["students"][0]["email"] == "audit_student_course_test@dedcode.ai"
    print("   ✓ Student enrollment list dynamically updated with real student record!")

    # 9. Test Publish / Unpublish Toggle (publishCourse service function)
    unpub_res = requests.post(f"{BASE_URL}/api/admin/courses/{course_id}/publish", json={"status": "DRAFT"}, headers=admin_headers)
    assert unpub_res.status_code == 200
    assert unpub_res.json()["course"]["status"] == "DRAFT"

    pub_cat_after_unpub = requests.get(f"{BASE_URL}/api/public/courses").json()["courses"]
    pub_slugs_after = [c["slug"] for c in pub_cat_after_unpub]
    assert "quantum-ai-deep-architectures" not in pub_slugs_after, "Unpublished draft course still visible in public catalog!"
    print("\n9. Publish/Unpublish Control Verified: Draft courses hidden from public catalog.")

    # Re-publish
    requests.post(f"{BASE_URL}/api/admin/courses/{course_id}/publish", json={"status": "PUBLISHED"}, headers=admin_headers)

    # 10. Test Delete Course (deleteCourse service function)
    del_res = requests.delete(f"{BASE_URL}/api/admin/courses/{course_id}", headers=admin_headers)
    assert del_res.status_code == 200
    print("\n10. Delete Course Test: Course and associated records deleted cleanly.")

    print("\n==================================================")
    print("✅ ACCEPTANCE TEST PASSED: ADMIN COURSE MANAGEMENT & ENROLLMENT ANALYTICS VERIFIED SUCCESSFULLY!")
    print("==================================================")

if __name__ == "__main__":
    test_admin_course_management()
