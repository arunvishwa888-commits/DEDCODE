import os
import sys
import json
import sqlite3
import jwt
import hashlib
import re
import datetime
import secrets
import base64
import uuid
import mimetypes
import urllib.request
import urllib.parse
from werkzeug.utils import secure_filename
from flask import Flask, request, jsonify, render_template, send_from_directory, redirect, make_response

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Load .env configuration file if present
env_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", ".env")
if os.path.exists(env_path):
    with open(env_path, "r", encoding="utf-8") as f:
        for line in f:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                k, v = line.split("=", 1)
                os.environ.setdefault(k.strip(), v.strip().strip("'\""))

from database import DB_PATH, get_db_connection, init_db
from ai_agents import (
    RAGAITutorAgent, LearningDebtEngine, VisualCodeRepresentationEngine, AIProjectMentorAgent
)
from recommendation_engine import (
    get_student_profile, save_student_profile, generate_personalized_recommendations, generate_recommendations_from_preferences
)
from mentor_engine import (
    get_student_learning_profile, save_student_learning_profile,
    get_mentor_profile, list_mentors, allocate_mentor_for_student,
    get_active_mentor_for_student, verify_mentor_student_assignment,
    get_mentor_students_list, get_unassigned_students_list,
    generate_video_stream_token, validate_video_stream_token
)

app = Flask(__name__, static_folder="../static", template_folder="../templates")
app.config["SECRET_KEY"] = "dedcode-learndebt-secret-key-2026"
app.config["TEMPLATES_AUTO_RELOAD"] = True

def is_valid_google_client_id(cid):
    if not cid:
        return False
    cid_str = str(cid).strip()
    placeholders = [
        "your_client_id", "your-client-id", "your_google_client_id",
        "dedcode-google-client-id", "test", "undefined", "null"
    ]
    if any(p in cid_str.lower() for p in placeholders):
        return False
    return cid_str.endswith(".apps.googleusercontent.com") or len(cid_str) > 20

def validate_google_oauth_config():
    client_id = os.getenv("GOOGLE_CLIENT_ID", "")
    client_secret = os.getenv("GOOGLE_CLIENT_SECRET", "")
    redirect_uri = os.getenv("GOOGLE_REDIRECT_URI", "http://localhost:5050/api/auth/google/callback")
    
    is_valid_id = is_valid_google_client_id(client_id)
    has_secret = bool(client_secret and "secret" not in client_secret.lower() and len(client_secret) > 8)
    prefix = client_id[:16] + "..." if len(client_id) > 16 else (client_id or "MISSING")

    print("\n==================================================")
    print("DEDCODE GOOGLE OAUTH CONFIGURATION CHECK")
    print("==================================================")
    if is_valid_id:
        print(f"✓ Google Client ID: Configured (Prefix: {prefix})")
    else:
        print(f"✗ Google Client ID: Invalid/Placeholder ({prefix})")
        print("  -> Set GOOGLE_CLIENT_ID in .env from Google Cloud Console (APIs & Services -> Credentials)")
    
    if has_secret:
        print("✓ Google Client Secret: Configured")
    else:
        print("✗ Google Client Secret: Missing or placeholder")
        print("  -> Set GOOGLE_CLIENT_SECRET in .env from Google Cloud Console")
        
    print(f"✓ Google Redirect URI: {redirect_uri}")
    print("==================================================\n")

# Run startup configuration check
validate_google_oauth_config()

# Instantiate AI Agents
rag_tutor = RAGAITutorAgent()
debt_engine = LearningDebtEngine()
code_visualizer = VisualCodeRepresentationEngine()
project_mentor = AIProjectMentorAgent()

# ================= HELPER UTILITIES & SHARED SERVICES =================

def get_youtube_video_id(url):
    if not url:
        return None
    url_str = str(url).strip()
    patterns = [
        r'(?:v=|\/embed\/|\/watch\?v=|\/shorts\/|youtu\.be\/)([a-zA-Z0-9_-]{11})',
        r'^([a-zA-Z0-9_-]{11})$'
    ]
    for pattern in patterns:
        match = re.search(pattern, url_str)
        if match:
            v_id = match.group(1)
            if v_id != "invalid_url" and not v_id.startswith("http"):
                return v_id
    return None

def decode_token(req):
    auth_header = req.headers.get("Authorization")
    if not auth_header or not auth_header.startswith("Bearer "):
        return None
    token = auth_header.split(" ")[1]
    try:
        return jwt.decode(token, app.config["SECRET_KEY"], algorithms=["HS256"])
    except Exception:
        return None

def verify_student(req):
    payload = decode_token(req)
    if not payload or payload.get("role") != "STUDENT":
        return None
    return payload

def verify_mentor(req):
    payload = decode_token(req)
    if not payload or payload.get("role") != "MENTOR":
        return None
    return payload

def verify_admin(req):
    payload = decode_token(req)
    if not payload or payload.get("role") != "ADMIN":
        return None
    return payload

def verify_mentor_or_admin(req):
    payload = decode_token(req)
    if not payload or payload.get("role") not in ("MENTOR", "ADMIN"):
        return None
    return payload

def log_activity(conn, user_id, action_type, description, metadata=None):
    try:
        cursor = conn.cursor()
        meta_str = json.dumps(metadata) if metadata else None
        cursor.execute("""
        INSERT INTO activity_logs (user_id, action_type, description, metadata_json)
        VALUES (?, ?, ?, ?)
        """, (user_id, action_type, description, meta_str))
    except Exception as e:
        try:
            cursor = conn.cursor()
            cursor.execute("""
            INSERT INTO activity_logs (user_id, action_type, description)
            VALUES (?, ?, ?)
            """, (user_id, action_type, description))
        except Exception as ex:
            print(f"Error logging activity: {ex}")

def ensure_user_subscription(conn, user_id, plan_name="Individual Learning", billing_cycle="Monthly", price_inr=499):
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM subscriptions WHERE user_id = ?", (user_id,))
    sub = cursor.fetchone()
    if not sub:
        cursor.execute("""
        INSERT INTO subscriptions (user_id, plan_name, billing_cycle, price_inr, status)
        VALUES (?, ?, ?, ?, 'ACTIVE')
        """, (user_id, plan_name, billing_cycle, price_inr))
        conn.commit()
        cursor.execute("SELECT * FROM subscriptions WHERE user_id = ?", (user_id,))
        sub = cursor.fetchone()
    return dict(sub)

# ================= SHARED BACKEND SERVICE FUNCTIONS & SETTINGS =================

def get_system_setting(conn, key, default_val):
    try:
        cursor = conn.cursor()
        cursor.execute("SELECT value FROM system_settings WHERE key = ?", (key,))
        row = cursor.fetchone()
        if row and row["value"] is not None:
            return row["value"]
    except Exception:
        pass
    return default_val

def set_system_setting(conn, key, value, description=None):
    cursor = conn.cursor()
    cursor.execute("""
    INSERT INTO system_settings (key, value, description, updated_at)
    VALUES (?, ?, ?, CURRENT_TIMESTAMP)
    ON CONFLICT(key) DO UPDATE SET
        value = excluded.value,
        description = COALESCE(excluded.description, system_settings.description),
        updated_at = CURRENT_TIMESTAMP
    """, (key, str(value), description))
    conn.commit()

def award_module_completion_credits(conn, user_id, module_id, course_id, module_title=None):
    """
    Awards configured credits (default +3) to user_id for completing module_id.
    Idempotent: Uses credit_transactions partial unique index and check to guarantee single award per module.
    Amount comes from dynamic system_settings configuration.
    """
    cursor = conn.cursor()
    cursor.execute("""
    SELECT id FROM credit_transactions 
    WHERE user_id = ? AND module_id = ? AND type = 'MODULE_COMPLETION'
    """, (user_id, module_id))
    if cursor.fetchone():
        cursor.execute("SELECT credit_balance FROM users WHERE id = ?", (user_id,))
        r = cursor.fetchone()
        return 0, (r["credit_balance"] if r and r["credit_balance"] is not None else 0)

    reward_str = get_system_setting(conn, "module_credit_reward", "3")
    reward_amount = int(reward_str) if str(reward_str).isdigit() else 3

    if not module_title:
        cursor.execute("SELECT title FROM modules WHERE id = ?", (module_id,))
        m = cursor.fetchone()
        module_title = m["title"] if m else f"Module #{module_id}"

    desc = f"Completed module: {module_title} (+{reward_amount} credits)"
    try:
        cursor.execute("""
        INSERT INTO credit_transactions (user_id, module_id, course_id, amount, type, description)
        VALUES (?, ?, ?, ?, 'MODULE_COMPLETION', ?)
        """, (user_id, module_id, course_id, reward_amount, desc))
        
        cursor.execute("""
        UPDATE users SET credit_balance = COALESCE(credit_balance, 0) + ? WHERE id = ?
        """, (reward_amount, user_id))

        cursor.execute("SELECT credit_balance FROM users WHERE id = ?", (user_id,))
        r = cursor.fetchone()
        return reward_amount, (r["credit_balance"] if r else 0)
    except sqlite3.IntegrityError:
        cursor.execute("SELECT credit_balance FROM users WHERE id = ?", (user_id,))
        r = cursor.fetchone()
        return 0, (r["credit_balance"] if r and r["credit_balance"] is not None else 0)

def get_user_credit_summary(conn, user_id):
    cursor = conn.cursor()
    cursor.execute("SELECT credit_balance FROM users WHERE id = ?", (user_id,))
    row = cursor.fetchone()
    balance = row["credit_balance"] if row and row["credit_balance"] is not None else 0
    
    # 1000 credits = 10% discount max. 100 credits = 1% discount.
    discount_pct = min(balance // 100, 10)
    
    if discount_pct >= 10:
        next_tier_credits = 1000
        credits_needed = 0
        max_tier_reached = True
    else:
        next_tier_credits = (discount_pct + 1) * 100
        credits_needed = next_tier_credits - balance
        max_tier_reached = False

    cursor.execute("""
    SELECT id, module_id, course_id, amount, type, description, created_at
    FROM credit_transactions
    WHERE user_id = ?
    ORDER BY created_at DESC, id DESC
    """, (user_id,))
    history = [dict(r) for r in cursor.fetchall()]

    return {
        "credit_balance": balance,
        "discount_percentage": discount_pct,
        "next_tier_credits": next_tier_credits,
        "credits_needed_for_next_tier": credits_needed,
        "max_tier_reached": max_tier_reached,
        "history": history
    }

def get_student_analytics(user_id):
    """SINGLE SOURCE OF TRUTH FOR A STUDENT RECORD"""
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT id, name, email, role, streak_days, credit_balance, created_at FROM users WHERE id = ?", (user_id,))
    user = cursor.fetchone()
    if not user:
        conn.close()
        return None

    u_dict = dict(user)
    credit_summary = get_user_credit_summary(conn, user_id)

    # Subscription
    cursor.execute("SELECT * FROM subscriptions WHERE user_id = ?", (user_id,))
    sub_row = cursor.fetchone()
    if not sub_row:
        cursor.execute("""
        INSERT INTO subscriptions (user_id, plan_name, billing_cycle, price_inr, status)
        VALUES (?, 'Individual Learning', 'Monthly', 499, 'ACTIVE')
        """, (user_id,))
        conn.commit()
        cursor.execute("SELECT * FROM subscriptions WHERE user_id = ?", (user_id,))
        sub_row = cursor.fetchone()
    
    sub_dict = dict(sub_row) if sub_row else {
        "id": None, "plan_name": "Individual Learning", "billing_cycle": "Monthly",
        "price_inr": 499, "status": "ACTIVE", "created_at": u_dict["created_at"]
    }

    # Enrolled courses
    cursor.execute("""
    SELECT c.*, e.id as enrollment_id, e.progress_pct, e.status as enrollment_status, e.enrolled_at, e.last_accessed_at, e.subscription_id
    FROM enrollments e
    JOIN courses c ON e.course_id = c.id
    WHERE e.user_id = ?
    ORDER BY e.last_accessed_at DESC
    """, (user_id,))
    enrolled_rows = cursor.fetchall()
    
    enrolled_courses = []
    for c in enrolled_rows:
        c_dict = dict(c)
        cursor.execute("SELECT COUNT(*) as total FROM modules WHERE course_id = ?", (c["id"],))
        total_m = cursor.fetchone()["total"] or 1
        
        cursor.execute("SELECT COUNT(*) as comp FROM learning_progress WHERE user_id = ? AND course_id = ? AND completed = 1", (user_id, c["id"]))
        comp_m = cursor.fetchone()["comp"] or 0

        real_prog_pct = min(100, int((comp_m / total_m) * 100))
        c_dict["progress_pct"] = real_prog_pct
        c_dict["modules_completed"] = comp_m
        c_dict["total_modules"] = total_m

        # Next module
        cursor.execute("""
        SELECT id, slug, title, order_index FROM modules 
        WHERE course_id = ? AND id NOT IN (
            SELECT module_id FROM learning_progress WHERE user_id = ? AND course_id = ? AND completed = 1
        )
        ORDER BY order_index ASC LIMIT 1
        """, (c["id"], user_id, c["id"]))
        next_m = cursor.fetchone()
        if not next_m:
            cursor.execute("SELECT id, slug, title, order_index FROM modules WHERE course_id = ? ORDER BY order_index DESC LIMIT 1", (c["id"],))
            next_m = cursor.fetchone()

        c_dict["current_module"] = next_m["title"] if next_m else "Module 01"
        c_dict["current_module_slug"] = next_m["slug"] if next_m else "1"
        enrolled_courses.append(c_dict)

    # Mastered concepts count
    cursor.execute("SELECT COUNT(*) as total FROM learning_progress WHERE user_id = ? AND completed = 1", (user_id,))
    comp_row = cursor.fetchone()
    concepts_mastered = comp_row["total"] if comp_row else 0

    # Learning Debt summary
    cursor.execute("SELECT AVG(learning_debt_pct) as avg_debt, COUNT(*) as count FROM learning_debt WHERE user_id = ?", (user_id,))
    debt_row = cursor.fetchone()
    if debt_row and debt_row["count"] > 0 and debt_row["avg_debt"] is not None:
        avg_debt = int(debt_row["avg_debt"])
        avg_debt_display = f"{avg_debt}%"
    else:
        avg_debt = None
        avg_debt_display = "N/A"

    # Last activity
    cursor.execute("SELECT timestamp, description FROM activity_logs WHERE user_id = ? ORDER BY timestamp DESC LIMIT 1", (user_id,))
    act_row = cursor.fetchone()
    last_activity = act_row["timestamp"] if act_row else u_dict["created_at"]

    conn.close()

    has_enrollments = len(enrolled_courses) > 0
    active_course = enrolled_courses[0] if has_enrollments else None

    if has_enrollments:
        overall_progress = int(sum(c["progress_pct"] for c in enrolled_courses) / len(enrolled_courses))
    else:
        overall_progress = 0

    return {
        "student": u_dict,
        "subscription": sub_dict,
        "enrolled_courses": enrolled_courses,
        "has_enrollments": has_enrollments,
        "active_course": active_course,
        "overall_progress_pct": overall_progress,
        "learning_debt_pct": avg_debt,
        "learning_debt_display": avg_debt_display,
        "concepts_mastered": concepts_mastered,
        "last_activity": last_activity,
        "credit_summary": credit_summary,
        "status": "Active" if has_enrollments else "Registered"
    }

def get_dashboard_stats():
    """SINGLE SOURCE OF TRUTH FOR GLOBAL ADMIN STATS"""
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) as count FROM users WHERE role = 'STUDENT'")
    total_students = cursor.fetchone()["count"] or 0

    cursor.execute("SELECT COUNT(DISTINCT user_id) as count FROM enrollments WHERE status = 'ACTIVE'")
    active_students = cursor.fetchone()["count"] or 0

    cursor.execute("SELECT COUNT(*) as count FROM courses")
    total_courses = cursor.fetchone()["count"] or 0

    cursor.execute("SELECT COUNT(*) as count FROM courses WHERE is_published = 1 OR status = 'PUBLISHED'")
    published_courses = cursor.fetchone()["count"] or 0

    cursor.execute("SELECT COUNT(*) as count FROM courses WHERE is_published = 0 OR status = 'DRAFT'")
    draft_courses = cursor.fetchone()["count"] or 0

    cursor.execute("SELECT COUNT(*) as count FROM modules")
    total_modules = cursor.fetchone()["count"] or 0

    cursor.execute("SELECT COUNT(*) as count FROM projects")
    total_projects = cursor.fetchone()["count"] or 0

    cursor.execute("SELECT COUNT(*) as count FROM enrollments WHERE status = 'ACTIVE'")
    active_enrollments = cursor.fetchone()["count"] or 0

    cursor.execute("SELECT AVG(learning_debt_pct) as avg_debt, COUNT(*) as count FROM learning_debt")
    avg_debt_row = cursor.fetchone()
    if avg_debt_row and avg_debt_row["count"] > 0 and avg_debt_row["avg_debt"] is not None:
        avg_debt_display = f"{int(avg_debt_row['avg_debt'])}%"
    else:
        avg_debt_display = "N/A"

    cursor.execute("""
    SELECT a.id, a.user_id, u.name as user_name, u.email as user_email, a.action_type, a.description, a.timestamp
    FROM activity_logs a
    LEFT JOIN users u ON a.user_id = u.id
    ORDER BY a.timestamp DESC LIMIT 15
    """)
    recent_activity = [dict(r) for r in cursor.fetchall()]

    conn.close()

    return {
        "total_students": total_students,
        "active_students": active_students,
        "total_courses": total_courses,
        "published_courses": published_courses,
        "draft_courses": draft_courses,
        "total_modules": total_modules,
        "total_projects": total_projects,
        "active_enrollments": active_enrollments,
        "average_learning_debt_pct": avg_debt_display,
        "recent_activity": recent_activity
    }

def get_enrollment_analytics():
    """SINGLE SOURCE OF TRUTH FOR ENROLLMENT RECORDS (STRICTLY DEDUPLICATED)"""
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
    SELECT 
        e.id as enrollment_id,
        u.id as student_id,
        u.name as student_name,
        u.email as student_email,
        s.id as subscription_id,
        COALESCE(s.plan_name, 'Individual Learning') as subscription_plan,
        COALESCE(s.billing_cycle, 'Monthly') as billing_cycle,
        COALESCE(s.price_inr, 499) as amount,
        COALESCE(s.status, 'ACTIVE') as subscription_status,
        c.id as course_id,
        c.slug as course_slug,
        c.title as course_title,
        e.enrolled_at,
        e.progress_pct,
        e.status as course_status,
        e.last_accessed_at
    FROM enrollments e
    JOIN users u ON e.user_id = u.id
    JOIN courses c ON e.course_id = c.id
    LEFT JOIN (
        SELECT user_id, max(id) as id, plan_name, billing_cycle, price_inr, status 
        FROM subscriptions 
        GROUP BY user_id
    ) s ON u.id = s.user_id
    ORDER BY e.enrolled_at DESC
    """)
    rows = [dict(r) for r in cursor.fetchall()]
    conn.close()

    seen_enrollments = set()
    unique_rows = []
    for r in rows:
        key = (r["student_id"], r["course_id"])
        if key not in seen_enrollments:
            seen_enrollments.add(key)
            unique_rows.append(r)

    return unique_rows

# ================= CANONICAL COURSE & ENROLLMENT SERVICE FUNCTIONS =================

def _parse_course_json_fields(c_dict):
    """Helper to safely parse all array/JSON metadata fields on a course dict."""
    json_keys = [
        ("learning_outcomes_json", "learning_outcomes"),
        ("skills_covered_json", "skills_covered"),
        ("career_paths_json", "career_paths"),
        ("prerequisites_json", "prerequisites"),
        ("recommended_before_json", "recommended_before"),
        ("recommended_after_json", "recommended_after"),
        ("coding_languages_json", "coding_languages")
    ]
    for raw_k, parsed_k in json_keys:
        raw_val = c_dict.get(raw_k)
        if raw_val:
            try:
                c_dict[parsed_k] = json.loads(raw_val) if isinstance(raw_val, str) else raw_val
            except Exception:
                c_dict[parsed_k] = []
        else:
            c_dict[parsed_k] = []
    
    c_dict["category"] = c_dict.get("category") or "Software Engineering"
    c_dict["difficulty"] = c_dict.get("difficulty") or c_dict.get("level") or "Intermediate"
    c_dict["level"] = c_dict["difficulty"]
    c_dict["duration"] = c_dict.get("duration") or c_dict.get("estimated_duration") or "10 Weeks"
    c_dict["estimated_duration"] = c_dict["duration"]
    c_dict["instructor_name"] = c_dict.get("instructor_name") or "DEDCODE Faculty"
    c_dict["learning_style"] = c_dict.get("learning_style") or "Project-based"
    c_dict["price_inr"] = c_dict.get("price_inr") if c_dict.get("price_inr") is not None else 2000
    c_dict["status"] = c_dict.get("status") or ("PUBLISHED" if c_dict.get("is_published") else "DRAFT")
    c_dict["is_published"] = 1 if c_dict["status"] == "PUBLISHED" else 0
    return c_dict

def get_courses(admin_view=False):
    """
    REQUIRED SERVICE FUNCTION: getCourses(admin_view=False)
    Single source of truth for all courses.
    If admin_view is False, returns only published courses (is_published = 1 AND status = 'PUBLISHED').
    If admin_view is True, returns all courses (PUBLISHED, DRAFT, ARCHIVED) with real-time analytics.
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    if admin_view:
        cursor.execute("SELECT * FROM courses ORDER BY id ASC")
    else:
        cursor.execute("SELECT * FROM courses WHERE is_published = 1 AND (status IS NULL OR status = 'PUBLISHED') ORDER BY id ASC")
    
    courses_rows = cursor.fetchall()
    result = []
    
    for c in courses_rows:
        c_dict = dict(c)
        c_id = c_dict["id"]
        c_dict = _parse_course_json_fields(c_dict)

        # Count modules & projects
        cursor.execute("SELECT COUNT(*) as cnt FROM modules WHERE course_id = ?", (c_id,))
        c_dict["total_modules"] = cursor.fetchone()["cnt"] or 0
        c_dict["module_count"] = c_dict["total_modules"]

        cursor.execute("SELECT COUNT(*) as cnt FROM projects WHERE course_id = ?", (c_id,))
        c_dict["total_projects"] = cursor.fetchone()["cnt"] or 0
        c_dict["project_count"] = c_dict["total_projects"]

        # Real DB enrollment analytics
        cursor.execute("SELECT COUNT(DISTINCT user_id) as cnt FROM enrollments WHERE course_id = ? AND status = 'ACTIVE'", (c_id,))
        c_dict["total_enrolled"] = cursor.fetchone()["cnt"] or 0

        cursor.execute("""
        SELECT COUNT(DISTINCT user_id) as cnt FROM enrollments 
        WHERE course_id = ? AND status = 'ACTIVE' AND (progress_pct > 0 OR last_accessed_at >= datetime('now', '-30 days'))
        """, (c_id,))
        c_dict["active_learners"] = cursor.fetchone()["cnt"] or 0

        cursor.execute("SELECT COUNT(DISTINCT user_id) as cnt FROM enrollments WHERE course_id = ? AND (status = 'COMPLETED' OR progress_pct = 100)", (c_id,))
        c_dict["completed_students"] = cursor.fetchone()["cnt"] or 0

        cursor.execute("SELECT COUNT(DISTINCT user_id) as cnt FROM enrollments WHERE course_id = ? AND progress_pct = 0", (c_id,))
        c_dict["not_started_students"] = cursor.fetchone()["cnt"] or 0

        cursor.execute("SELECT AVG(progress_pct) as avg_p FROM enrollments WHERE course_id = ?", (c_id,))
        avg_row = cursor.fetchone()
        c_dict["average_progress_pct"] = round(avg_row["avg_p"], 1) if (avg_row and avg_row["avg_p"] is not None) else 0

        result.append(c_dict)

    conn.close()
    return result

getCourses = get_courses

def get_course(course_id):
    """
    REQUIRED SERVICE FUNCTION: getCourse(courseId)
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    if isinstance(course_id, int) or (isinstance(course_id, str) and course_id.isdigit()):
        cursor.execute("SELECT * FROM courses WHERE id = ?", (int(course_id),))
    else:
        cursor.execute("SELECT * FROM courses WHERE slug = ?", (str(course_id),))
    
    course = cursor.fetchone()
    if not course:
        conn.close()
        return None

    c_dict = dict(course)
    c_id = c_dict["id"]
    c_dict = _parse_course_json_fields(c_dict)
    conn.close()

    c_dict["enrollment_stats"] = get_course_enrollment_stats(c_id)
    c_dict["module_stats"] = get_course_module_stats(c_id)
    c_dict["students"] = get_course_students(c_id)
    c_dict["total_modules"] = len(c_dict["module_stats"])

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT COUNT(*) as cnt FROM projects WHERE course_id = ?", (c_id,))
    c_dict["total_projects"] = cursor.fetchone()["cnt"] or 0
    conn.close()

    return c_dict

getCourse = get_course

def create_course(data):
    """
    REQUIRED SERVICE FUNCTION: createCourse(data)
    Saves a new course to the real database with complete metadata.
    """
    title = data.get("title", "").strip()
    if not title:
        raise ValueError("Course title is required.")

    slug = data.get("slug", "").strip()
    if not slug:
        slug = re.sub(r'[^a-z0-9]+', '-', title.lower()).strip('-')

    description = data.get("description", "").strip() or f"Master {title} with continuous learning and real projects."
    category = data.get("category", "").strip() or "Software Engineering"
    difficulty = data.get("difficulty") or data.get("level") or "Intermediate"
    duration = data.get("duration") or data.get("estimated_duration") or "10 Weeks"
    instructor_name = data.get("instructor_name") or data.get("instructor") or "DEDCODE Faculty"
    learning_style = data.get("learning_style") or "Project-based"
    price_inr = int(data.get("price_inr", 2000)) if data.get("price_inr") is not None else 2000
    thumbnail_url = data.get("thumbnail_url") or data.get("thumbnail") or "https://images.unsplash.com/photo-1517694712202-14dd9538aa97?w=600&auto=format&fit=crop"
    status = data.get("status", "DRAFT").upper()
    is_published = 1 if status == "PUBLISHED" else 0

    def _to_json_str(val):
        if val is None:
            return "[]"
        if isinstance(val, (list, dict)):
            return json.dumps(val)
        if isinstance(val, str):
            val_s = val.strip()
            if val_s.startswith("[") or val_s.startswith("{"):
                return val_s
            return json.dumps([s.strip() for s in val_s.split(",") if s.strip()])
        return "[]"

    learning_outcomes_json = _to_json_str(data.get("learning_outcomes") or data.get("learning_objectives"))
    skills_covered_json = _to_json_str(data.get("skills_covered") or data.get("skills"))
    career_paths_json = _to_json_str(data.get("career_paths") or data.get("careerPaths"))
    prerequisites_json = _to_json_str(data.get("prerequisites") or data.get("prereqs"))
    coding_languages_json = _to_json_str(data.get("coding_languages") or data.get("languages"))
    recommended_before_json = _to_json_str(data.get("recommended_before"))
    recommended_after_json = _to_json_str(data.get("recommended_after"))

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT id FROM courses WHERE slug = ?", (slug,))
    if cursor.fetchone():
        slug = f"{slug}-{int(datetime.datetime.now().timestamp())}"

    cursor.execute("""
    INSERT INTO courses (
        title, slug, description, category, difficulty, level, duration, estimated_duration,
        instructor_name, learning_style, price_inr, thumbnail_url, status, is_published,
        learning_outcomes_json, skills_covered_json, career_paths_json, prerequisites_json,
        recommended_before_json, recommended_after_json, coding_languages_json,
        created_at, updated_at
    )
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
    """, (
        title, slug, description, category, difficulty, difficulty, duration, duration,
        instructor_name, learning_style, price_inr, thumbnail_url, status, is_published,
        learning_outcomes_json, skills_covered_json, career_paths_json, prerequisites_json,
        recommended_before_json, recommended_after_json, coding_languages_json
    ))

    c_id = cursor.lastrowid
    conn.commit()
    conn.close()

    return get_course(c_id)

createCourse = create_course

def update_course(course_id, data):
    """
    REQUIRED SERVICE FUNCTION: updateCourse(courseId, data)
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM courses WHERE id = ?", (course_id,))
    c_row = cursor.fetchone()
    if not c_row:
        conn.close()
        return None

    c_dict = dict(c_row)
    title = data.get("title", c_dict["title"]).strip()
    slug = data.get("slug", c_dict["slug"]).strip()
    description = data.get("description", c_dict["description"]).strip()
    category = data.get("category", c_dict.get("category", "Software Engineering")).strip()
    difficulty = data.get("difficulty") or data.get("level") or c_dict.get("difficulty", "Intermediate")
    duration = data.get("duration") or data.get("estimated_duration") or c_dict.get("duration", "10 Weeks")
    instructor_name = data.get("instructor_name") or data.get("instructor") or c_dict.get("instructor_name", "DEDCODE Faculty")
    learning_style = data.get("learning_style", c_dict.get("learning_style", "Project-based"))
    price_inr = int(data.get("price_inr", c_dict.get("price_inr", 2000)))
    thumbnail_url = data.get("thumbnail_url") or data.get("thumbnail") or c_dict.get("thumbnail_url")
    status = data.get("status", c_dict.get("status", "PUBLISHED")).upper()
    is_published = 1 if status == "PUBLISHED" else 0

    def _to_json_str(val, default_raw):
        if val is None:
            return default_raw or "[]"
        if isinstance(val, (list, dict)):
            return json.dumps(val)
        if isinstance(val, str):
            val_s = val.strip()
            if val_s.startswith("[") or val_s.startswith("{"):
                return val_s
            return json.dumps([s.strip() for s in val_s.split(",") if s.strip()])
        return default_raw or "[]"

    learning_outcomes_json = _to_json_str(data.get("learning_outcomes") or data.get("learning_objectives"), c_dict.get("learning_outcomes_json"))
    skills_covered_json = _to_json_str(data.get("skills_covered") or data.get("skills"), c_dict.get("skills_covered_json"))
    career_paths_json = _to_json_str(data.get("career_paths") or data.get("careerPaths"), c_dict.get("career_paths_json"))
    prerequisites_json = _to_json_str(data.get("prerequisites") or data.get("prereqs"), c_dict.get("prerequisites_json"))
    coding_languages_json = _to_json_str(data.get("coding_languages") or data.get("languages"), c_dict.get("coding_languages_json"))

    cursor.execute("""
    UPDATE courses SET
        title = ?, slug = ?, description = ?, category = ?, difficulty = ?, level = ?,
        duration = ?, estimated_duration = ?, instructor_name = ?, learning_style = ?,
        price_inr = ?, thumbnail_url = ?, status = ?, is_published = ?,
        learning_outcomes_json = ?, skills_covered_json = ?, career_paths_json = ?,
        prerequisites_json = ?, coding_languages_json = ?,
        updated_at = CURRENT_TIMESTAMP
    WHERE id = ?
    """, (
        title, slug, description, category, difficulty, difficulty,
        duration, duration, instructor_name, learning_style,
        price_inr, thumbnail_url, status, is_published,
        learning_outcomes_json, skills_covered_json, career_paths_json,
        prerequisites_json, coding_languages_json,
        course_id
    ))

    conn.commit()
    conn.close()

    return get_course(course_id)

updateCourse = update_course

def duplicate_course(course_id):
    """
    Duplicates an existing course as a new DRAFT course with modules, videos, content items, and assessments.
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM courses WHERE id = ?", (course_id,))
    orig = cursor.fetchone()
    if not orig:
        conn.close()
        raise ValueError("Original course not found.")

    orig_dict = dict(orig)
    new_title = f"Copy of {orig_dict['title']}"
    base_slug = f"{orig_dict['slug']}-copy"
    timestamp = int(datetime.datetime.now().timestamp())
    new_slug = f"{base_slug}-{timestamp}"

    cursor.execute("""
    INSERT INTO courses (
        title, slug, description, category, difficulty, level, duration, estimated_duration,
        instructor_name, learning_style, price_inr, thumbnail_url, status, is_published,
        learning_outcomes_json, skills_covered_json, career_paths_json, prerequisites_json,
        recommended_before_json, recommended_after_json, coding_languages_json,
        created_at, updated_at
    )
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'DRAFT', 0, ?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP, CURRENT_TIMESTAMP)
    """, (
        new_title, new_slug, orig_dict["description"], orig_dict.get("category", "Software Engineering"),
        orig_dict.get("difficulty", "Intermediate"), orig_dict.get("level", "Intermediate"),
        orig_dict.get("duration", "10 Weeks"), orig_dict.get("estimated_duration", "10 Weeks"),
        orig_dict.get("instructor_name", "DEDCODE Faculty"), orig_dict.get("learning_style", "Project-based"),
        orig_dict.get("price_inr", 2000), orig_dict.get("thumbnail_url"),
        orig_dict.get("learning_outcomes_json", "[]"), orig_dict.get("skills_covered_json", "[]"),
        orig_dict.get("career_paths_json", "[]"), orig_dict.get("prerequisites_json", "[]"),
        orig_dict.get("recommended_before_json", "[]"), orig_dict.get("recommended_after_json", "[]"),
        orig_dict.get("coding_languages_json", "[]")
    ))
    new_course_id = cursor.lastrowid

    # Duplicate modules
    cursor.execute("SELECT * FROM modules WHERE course_id = ? ORDER BY order_index ASC", (course_id,))
    orig_modules = cursor.fetchall()
    for m in orig_modules:
        m_dict = dict(m)
        cursor.execute("""
        INSERT INTO modules (
            course_id, slug, title, description, order_index, is_unlocked, key_concepts_json,
            content, passing_score, learning_objectives_json, estimated_duration
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (
            new_course_id, f"m{m_dict['order_index']:02d}", m_dict["title"], m_dict.get("description"),
            m_dict["order_index"], m_dict.get("is_unlocked", 1), m_dict.get("key_concepts_json", "[]"),
            m_dict.get("content"), m_dict.get("passing_score", 70), m_dict.get("learning_objectives_json", "[]"),
            m_dict.get("estimated_duration", "45 mins")
        ))
        new_module_id = cursor.lastrowid

        # Duplicate video
        cursor.execute("SELECT * FROM videos WHERE module_id = ?", (m_dict["id"],))
        v_row = cursor.fetchone()
        if v_row:
            v_dict = dict(v_row)
            cursor.execute("""
            INSERT INTO videos (module_id, title, provider, video_id, video_url, embed_url, professor, institution, source, duration, transcript, is_embeddable)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                new_module_id, v_dict["title"], v_dict.get("provider", "youtube"), v_dict["video_id"],
                v_dict["video_url"], v_dict["embed_url"], v_dict["professor"], v_dict["institution"],
                v_dict.get("source", "NPTEL"), v_dict.get("duration", "25:00"), v_dict.get("transcript", ""),
                v_dict.get("is_embeddable", 1)
            ))

        # Duplicate assessment
        cursor.execute("SELECT * FROM assessments WHERE module_id = ?", (m_dict["id"],))
        a_row = cursor.fetchone()
        if a_row:
            a_dict = dict(a_row)
            cursor.execute("INSERT INTO assessments (module_id, questions_json) VALUES (?, ?)", (new_module_id, a_dict["questions_json"]))

        # Duplicate content items
        cursor.execute("SELECT * FROM module_content_items WHERE module_id = ? ORDER BY order_index ASC", (m_dict["id"],))
        ci_rows = cursor.fetchall()
        for ci in ci_rows:
            ci_dict = dict(ci)
            cursor.execute("""
            INSERT INTO module_content_items (module_id, item_type, title, content_data_json, order_index, is_required)
            VALUES (?, ?, ?, ?, ?, ?)
            """, (new_module_id, ci_dict["item_type"], ci_dict["title"], ci_dict["content_data_json"], ci_dict["order_index"], ci_dict.get("is_required", 1)))

    conn.commit()
    conn.close()
    return get_course(new_course_id)

def delete_course(course_id, force=False):
    """
    REQUIRED SERVICE FUNCTION: deleteCourse(courseId)
    Rule 8: Deleting a course with active enrollments is blocked.
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(*) as active_cnt FROM enrollments WHERE course_id = ? AND status = 'ACTIVE'", (course_id,))
    active_cnt = cursor.fetchone()["active_cnt"] or 0
    if active_cnt > 0 and not force:
        conn.close()
        raise ValueError(f"Cannot delete course because it has {active_cnt} active student enrollment(s). Please unpublish or archive the course instead.")

    cursor.execute("SELECT id FROM modules WHERE course_id = ?", (course_id,))
    mod_ids = [r["id"] for r in cursor.fetchall()]

    for m_id in mod_ids:
        cursor.execute("DELETE FROM content_item_progress WHERE module_id = ?", (m_id,))
        cursor.execute("DELETE FROM module_content_items WHERE module_id = ?", (m_id,))
        cursor.execute("DELETE FROM videos WHERE module_id = ?", (m_id,))
        cursor.execute("DELETE FROM assessments WHERE module_id = ?", (m_id,))
        cursor.execute("DELETE FROM learning_progress WHERE module_id = ?", (m_id,))
        cursor.execute("DELETE FROM chat_messages WHERE module_id = ?", (m_id,))

    cursor.execute("DELETE FROM projects WHERE course_id = ?", (course_id,))
    cursor.execute("DELETE FROM learning_debt WHERE course_id = ?", (course_id,))
    cursor.execute("DELETE FROM enrollments WHERE course_id = ?", (course_id,))
    cursor.execute("DELETE FROM modules WHERE course_id = ?", (course_id,))
    cursor.execute("DELETE FROM courses WHERE id = ?", (course_id,))

    conn.commit()
    conn.close()
    return True

deleteCourse = delete_course

def validate_course_for_publish(course_id):
    """
    Validate that a course meets all curriculum and content criteria before publication.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM courses WHERE id = ?", (course_id,))
    course = cursor.fetchone()
    if not course:
        conn.close()
        return {"valid": False, "errors": ["Course not found"], "warnings": []}
    
    course_dict = dict(course)
    errors = []
    warnings = []

    title = (course_dict.get("title") or "").strip()
    desc = (course_dict.get("description") or "").strip()
    price = course_dict.get("price_inr")

    if not title:
        errors.append("Course title cannot be empty.")
    if not desc:
        errors.append("Course description cannot be empty.")
    if price is None or price < 0:
        errors.append("Base price must be 0 or a positive integer.")

    cursor.execute("SELECT * FROM modules WHERE course_id = ? ORDER BY order_index ASC", (course_id,))
    modules = [dict(m) for m in cursor.fetchall()]

    if len(modules) == 0:
        errors.append("Course must contain at least 1 module before it can be published.")
    else:
        for idx, m in enumerate(modules):
            m_id = m["id"]
            m_title = (m.get("title") or "").strip()
            if not m_title:
                errors.append(f"Module #{idx+1} has an empty title.")
            
            cursor.execute("SELECT COUNT(*) as count FROM module_content_items WHERE module_id = ?", (m_id,))
            ci_count = cursor.fetchone()["count"]

            cursor.execute("SELECT video_url FROM videos WHERE module_id = ?", (m_id,))
            vid = cursor.fetchone()

            cursor.execute("SELECT questions_json FROM assessments WHERE module_id = ?", (m_id,))
            ass = cursor.fetchone()
            q_count = 0
            if ass and ass["questions_json"]:
                try:
                    q_list = json.loads(ass["questions_json"])
                    q_count = len(q_list)
                except Exception:
                    q_count = 0

            if ci_count == 0 and not vid and q_count == 0:
                warnings.append(f"Module '{m_title}' currently has no lesson video, content items, or assessment quiz.")

    conn.close()
    return {
        "valid": len(errors) == 0,
        "errors": errors,
        "warnings": warnings,
        "course_id": course_id,
        "title": title
    }

def publish_course(course_id, status=None, force=False):
    """
    REQUIRED SERVICE FUNCTION: publishCourse(courseId)
    Publishes or unpublishes a course with validation check.
    """
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT status, is_published FROM courses WHERE id = ?", (course_id,))
    c_row = cursor.fetchone()
    if not c_row:
        conn.close()
        return None

    if status:
        new_status = status.upper()
    else:
        current_st = c_row["status"] or ("PUBLISHED" if c_row["is_published"] else "DRAFT")
        new_status = "DRAFT" if current_st == "PUBLISHED" else "PUBLISHED"
    
    is_pub = 1 if new_status == "PUBLISHED" else 0

    if new_status == "PUBLISHED" and not force:
        val = validate_course_for_publish(course_id)
        if not val["valid"]:
            conn.close()
            raise ValueError(f"Cannot publish course: {'; '.join(val['errors'])}")

    cursor.execute("UPDATE courses SET status = ?, is_published = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?",
                   (new_status, is_pub, course_id))
    conn.commit()
    conn.close()

    return get_course(course_id)

publishCourse = publish_course

def get_course_enrollment_stats(course_id):
    """
    REQUIRED SERVICE FUNCTION: getCourseEnrollmentStats(courseId)
    Calculated strictly from database records.
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(DISTINCT user_id) as cnt FROM enrollments WHERE course_id = ? AND status = 'ACTIVE'", (course_id,))
    total_enrolled = cursor.fetchone()["cnt"] or 0

    cursor.execute("""
    SELECT COUNT(DISTINCT user_id) as cnt FROM enrollments 
    WHERE course_id = ? AND status = 'ACTIVE' AND (progress_pct > 0 OR last_accessed_at >= datetime('now', '-30 days'))
    """, (course_id,))
    active_learners = cursor.fetchone()["cnt"] or 0

    cursor.execute("SELECT COUNT(DISTINCT user_id) as cnt FROM enrollments WHERE course_id = ? AND (status = 'COMPLETED' OR progress_pct = 100)", (course_id,))
    completed_students = cursor.fetchone()["cnt"] or 0

    cursor.execute("SELECT COUNT(DISTINCT user_id) as cnt FROM enrollments WHERE course_id = ? AND progress_pct = 0", (course_id,))
    not_started = cursor.fetchone()["cnt"] or 0

    cursor.execute("SELECT AVG(progress_pct) as avg_p FROM enrollments WHERE course_id = ?", (course_id,))
    avg_row = cursor.fetchone()
    avg_progress = round(avg_row["avg_p"], 1) if (avg_row and avg_row["avg_p"] is not None) else 0

    conn.close()

    return {
        "total_enrolled": total_enrolled,
        "active_learners": active_learners,
        "completed_students": completed_students,
        "not_started_students": not_started,
        "average_progress_pct": avg_progress
    }

getCourseEnrollmentStats = get_course_enrollment_stats

def get_course_module_stats(course_id):
    """
    REQUIRED SERVICE FUNCTION: getCourseModuleStats(courseId)
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT COUNT(DISTINCT user_id) as total_enrolled FROM enrollments WHERE course_id = ?", (course_id,))
    enrolled_count = cursor.fetchone()["total_enrolled"] or 0

    cursor.execute("SELECT * FROM modules WHERE course_id = ? ORDER BY order_index ASC", (course_id,))
    modules = cursor.fetchall()

    stats = []
    for m in modules:
        m_dict = dict(m)
        m_id = m_dict["id"]

        cursor.execute("SELECT COUNT(DISTINCT user_id) as cnt FROM learning_progress WHERE module_id = ?", (m_id,))
        started_students = cursor.fetchone()["cnt"] or 0

        cursor.execute("SELECT COUNT(DISTINCT user_id) as cnt FROM learning_progress WHERE module_id = ? AND completed = 1", (m_id,))
        completed_students = cursor.fetchone()["cnt"] or 0

        completion_pct = round((completed_students / enrolled_count * 100), 1) if enrolled_count > 0 else 0

        cursor.execute("SELECT id, video_id, title FROM videos WHERE module_id = ?", (m_id,))
        v_row = cursor.fetchone()
        v_dict = dict(v_row) if v_row else None

        stats.append({
            "module_id": m_id,
            "module_name": m_dict["title"],
            "module_slug": m_dict["slug"],
            "description": m_dict.get("description") or "",
            "module_order": m_dict["order_index"],
            "enrolled_students": enrolled_count,
            "started_students": started_students,
            "completed_students": completed_students,
            "completion_percentage": completion_pct,
            "has_video": bool(v_dict),
            "video_id": v_dict["video_id"] if v_dict else None
        })

    conn.close()
    return stats

getCourseModuleStats = get_course_module_stats

def get_course_students(course_id):
    """
    REQUIRED SERVICE FUNCTION: getCourseStudents(courseId)
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
    SELECT e.id as enrollment_id, e.user_id, u.name, u.email, e.enrolled_at, e.progress_pct, e.status, e.last_accessed_at,
           s.plan_name, s.billing_cycle
    FROM enrollments e
    JOIN users u ON e.user_id = u.id
    LEFT JOIN subscriptions s ON e.subscription_id = s.id
    WHERE e.course_id = ?
    ORDER BY e.enrolled_at DESC
    """, (course_id,))
    
    students = [dict(r) for r in cursor.fetchall()]
    conn.close()
    return students

getCourseStudents = get_course_students

def get_course_progress(course_id):
    """
    REQUIRED SERVICE FUNCTION: getCourseProgress(courseId)
    """
    return get_course_enrollment_stats(course_id)

getCourseProgress = get_course_progress

def create_module(course_id, data):
    """
    Module Management: Create Module
    """
    title = data.get("title", "").strip()
    if not title:
        raise ValueError("Module title is required.")

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT MAX(order_index) as max_idx FROM modules WHERE course_id = ?", (course_id,))
    max_idx = cursor.fetchone()["max_idx"] or 0
    order_index = data.get("order_index") or (max_idx + 1)

    slug = data.get("slug", "").strip()
    if not slug:
        slug = f"m0{order_index}" if order_index < 10 else f"m{order_index}"

    description = data.get("description", "").strip()
    key_concepts = data.get("key_concepts", [])
    key_concepts_json = json.dumps(key_concepts) if isinstance(key_concepts, list) else json.dumps([key_concepts])

    cursor.execute("""
    INSERT INTO modules (course_id, slug, title, description, order_index, is_unlocked, key_concepts_json)
    VALUES (?, ?, ?, ?, ?, 1, ?)
    """, (course_id, slug, title, description, order_index, key_concepts_json))
    
    module_id = cursor.lastrowid

    # Handle Video if provided
    video_url = data.get("video_url") or data.get("video")
    if video_url:
        video_id = get_youtube_video_id(video_url) or "gkJ8V2M4Wc0"
        embed_url = f"https://www.youtube-nocookie.com/embed/{video_id}?rel=0&playsinline=1"
        transcript = data.get("transcript", f"Lecture transcript for {title}")
        cursor.execute("""
        INSERT INTO videos (module_id, title, provider, video_id, video_url, embed_url, professor, institution, source, duration, transcript)
        VALUES (?, ?, 'youtube', ?, ?, ?, 'IIT Faculty', 'IIT Madras', 'NPTEL', '25:00', ?)
        ON CONFLICT(module_id) DO UPDATE SET video_id = excluded.video_id, video_url = excluded.video_url, embed_url = excluded.embed_url, transcript = excluded.transcript
        """, (module_id, title, video_id, video_url, embed_url, transcript))

    # Handle Assessment if provided
    assessment_questions = data.get("assessment_questions") or data.get("questions")
    if assessment_questions:
        q_json = json.dumps(assessment_questions) if isinstance(assessment_questions, list) else str(assessment_questions)
        cursor.execute("INSERT INTO assessments (module_id, questions_json) VALUES (?, ?)", (module_id, q_json))

    conn.commit()
    conn.close()

    return {
        "message": "Module created successfully",
        "module_id": module_id,
        "module": {
            "id": module_id,
            "course_id": course_id,
            "slug": slug,
            "title": title,
            "description": description,
            "order_index": order_index
        }
    }

def update_module(module_id, data):
    """
    Module Management: Edit Module
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM modules WHERE id = ?", (module_id,))
    m_row = cursor.fetchone()
    if not m_row:
        conn.close()
        return None

    m_dict = dict(m_row)
    title = data.get("title", m_dict["title"]).strip()
    slug = data.get("slug", m_dict["slug"]).strip()
    description = data.get("description", m_dict.get("description", "")).strip()
    order_index = data.get("order_index", m_dict["order_index"])

    cursor.execute("""
    UPDATE modules SET title = ?, slug = ?, description = ?, order_index = ?, updated_at = CURRENT_TIMESTAMP
    WHERE id = ?
    """, (title, slug, description, order_index, module_id))

    video_url = data.get("video_url") or data.get("video")
    if video_url:
        video_id = get_youtube_video_id(video_url) or "gkJ8V2M4Wc0"
        embed_url = f"https://www.youtube-nocookie.com/embed/{video_id}?rel=0&playsinline=1"
        transcript = data.get("transcript", f"Lecture transcript for {title}")
        cursor.execute("""
        INSERT INTO videos (module_id, title, provider, video_id, video_url, embed_url, professor, institution, source, duration, transcript)
        VALUES (?, ?, 'youtube', ?, ?, ?, 'IIT Faculty', 'IIT Madras', 'NPTEL', '25:00', ?)
        ON CONFLICT(module_id) DO UPDATE SET video_id = excluded.video_id, video_url = excluded.video_url, embed_url = excluded.embed_url, transcript = excluded.transcript
        """, (module_id, title, video_id, video_url, embed_url, transcript))

    conn.commit()
    conn.close()
    return {"message": "Module updated successfully", "module_id": module_id}

def delete_module(module_id):
    """
    Module Management: Delete Module
    """
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("DELETE FROM videos WHERE module_id = ?", (module_id,))
    cursor.execute("DELETE FROM assessments WHERE module_id = ?", (module_id,))
    cursor.execute("DELETE FROM learning_progress WHERE module_id = ?", (module_id,))
    cursor.execute("DELETE FROM chat_messages WHERE module_id = ?", (module_id,))
    cursor.execute("DELETE FROM modules WHERE id = ?", (module_id,))

    conn.commit()
    conn.close()
    return True

# ================= PUBLIC GENERAL WEBSITE & COURSE DISCOVERY =================

@app.route("/api/public/courses", methods=["GET"])
@app.route("/api/courses", methods=["GET"])
def public_courses():
    courses = get_courses(admin_view=False)
    return jsonify({"courses": courses})

@app.route("/api/public/courses/<slug>", methods=["GET"])
def public_course_detail(slug):
    course = get_course(slug)
    if not course or (course.get("status") != "PUBLISHED" and course.get("is_published") != 1):
        return jsonify({"error": "Course not found"}), 404

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, slug, title, description, order_index FROM modules WHERE course_id = ? ORDER BY order_index ASC", (course["id"],))
    modules = [dict(m) for m in cursor.fetchall()]

    cursor.execute("SELECT id, project_number, title, description, is_final FROM projects WHERE course_id = ? ORDER BY project_number ASC", (course["id"],))
    projects = [dict(p) for p in cursor.fetchall()]
    conn.close()

    return jsonify({
        "course": course,
        "modules": modules,
        "projects": projects
    })

# ================= ADMIN COURSE MANAGEMENT REST API =================

@app.route("/api/admin/courses", methods=["GET"])
def admin_courses():
    payload = verify_admin(request)
    if not payload:
        return jsonify({"error": "Administrator authorization required."}), 401
    
    courses = get_courses(admin_view=True)
    return jsonify({"courses": courses})

@app.route("/api/admin/courses", methods=["POST"])
def admin_create_course():
    payload = verify_admin(request)
    if not payload:
        return jsonify({"error": "Administrator authorization required."}), 401
    
    data = request.json or {}
    try:
        new_course = create_course(data)
        conn = get_db_connection()
        log_activity(conn, payload["user_id"], "CREATE_COURSE", f"Admin created course: {new_course['title']}")
        conn.commit()
        conn.close()
        return jsonify({"message": "Course created successfully!", "course": new_course}), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 400

@app.route("/api/admin/courses/<int:course_id>", methods=["GET"])
def admin_get_course_detail(course_id):
    payload = verify_admin(request)
    if not payload:
        return jsonify({"error": "Administrator authorization required."}), 401
    
    course = get_course(course_id)
    if not course:
        return jsonify({"error": "Course not found"}), 404
    
    return jsonify({
        "course": course,
        "enrollment_stats": course.get("enrollment_stats"),
        "module_stats": course.get("module_stats"),
        "students": course.get("students")
    })

@app.route("/api/admin/courses/<int:course_id>", methods=["PUT"])
def admin_update_course(course_id):
    payload = verify_admin(request)
    if not payload:
        return jsonify({"error": "Administrator authorization required."}), 401
    
    data = request.json or {}
    try:
        updated = update_course(course_id, data)
        if not updated:
            return jsonify({"error": "Course not found"}), 404
        
        conn = get_db_connection()
        log_activity(conn, payload["user_id"], "UPDATE_COURSE", f"Admin updated course #{course_id} ({updated['title']})")
        conn.commit()
        conn.close()
        return jsonify({"message": "Course updated successfully!", "course": updated})
    except Exception as e:
        return jsonify({"error": str(e)}), 400

@app.route("/api/admin/courses/<int:course_id>/duplicate", methods=["POST"])
def admin_duplicate_course(course_id):
    payload = verify_admin(request)
    if not payload:
        return jsonify({"error": "Administrator authorization required."}), 401
    
    try:
        dup = duplicate_course(course_id)
        conn = get_db_connection()
        log_activity(conn, payload["user_id"], "DUPLICATE_COURSE", f"Admin duplicated course #{course_id} as '{dup['title']}'")
        conn.commit()
        conn.close()
        return jsonify({"message": "Course duplicated successfully as draft!", "course": dup}), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 400

@app.route("/api/admin/courses/<int:course_id>/publish", methods=["POST"])
def admin_publish_course(course_id):
    payload = verify_admin(request)
    if not payload:
        return jsonify({"error": "Administrator authorization required."}), 401
    
    data = request.json or {}
    status = data.get("status", "PUBLISHED")
    c = publish_course(course_id, status)
    if not c:
        return jsonify({"error": "Course not found"}), 404
    
    conn = get_db_connection()
    log_activity(conn, payload["user_id"], "PUBLISH_COURSE", f"Admin set status of '{c['title']}' to {c['status']}")
    conn.commit()
    conn.close()
    return jsonify({"message": f"Course status set to {c['status']}", "course": c})

@app.route("/api/admin/courses/<int:course_id>/unpublish", methods=["POST"])
def admin_unpublish_course(course_id):
    payload = verify_admin(request)
    if not payload:
        return jsonify({"error": "Administrator authorization required."}), 401
    
    c = publish_course(course_id, "DRAFT")
    if not c:
        return jsonify({"error": "Course not found"}), 404
    
    conn = get_db_connection()
    log_activity(conn, payload["user_id"], "UNPUBLISH_COURSE", f"Admin unpublished '{c['title']}' to DRAFT")
    conn.commit()
    conn.close()
    return jsonify({"message": "Course unpublished (status set to DRAFT)", "course": c})

@app.route("/api/admin/courses/<int:course_id>", methods=["DELETE"])
def admin_delete_course(course_id):
    payload = verify_admin(request)
    if not payload:
        return jsonify({"error": "Administrator authorization required."}), 401
    
    force = request.args.get("force", "false").lower() == "true"
    try:
        delete_course(course_id, force=force)
        conn = get_db_connection()
        log_activity(conn, payload["user_id"], "DELETE_COURSE", f"Admin deleted course #{course_id}")
        conn.commit()
        conn.close()
        return jsonify({"message": "Course deleted successfully"})
    except ValueError as ve:
        return jsonify({"error": str(ve), "blocked": True}), 400
    except Exception as e:
        return jsonify({"error": str(e)}), 500

@app.route("/api/admin/settings", methods=["GET"])
def admin_get_settings():
    payload = verify_admin(request)
    if not payload:
        return jsonify({"error": "Administrator authorization required."}), 401
    
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT key, value, description FROM system_settings")
    rows = cursor.fetchall()
    settings = {r["key"]: {"value": str(r["value"]), "description": r["description"]} for r in rows}
    conn.close()
    return jsonify({"settings": settings, **settings})

@app.route("/api/admin/settings", methods=["PUT"])
def admin_update_settings():
    payload = verify_admin(request)
    if not payload:
        return jsonify({"error": "Administrator authorization required."}), 401
    
    data = request.json or {}
    conn = get_db_connection()
    for k, v in data.items():
        if isinstance(v, dict):
            val = v.get("value")
            desc = v.get("description")
        else:
            val = v
            desc = None
        set_system_setting(conn, k, str(val), description=desc)
    
    log_activity(conn, payload["user_id"], "UPDATE_SETTINGS", "Admin updated system settings")
    conn.commit()
    conn.close()
    return jsonify({"message": "Settings updated successfully!"})

@app.route("/api/admin/courses/<int:course_id>/modules", methods=["POST"])
def admin_create_module(course_id):
    payload = verify_admin(request)
    if not payload:
        return jsonify({"error": "Administrator authorization required."}), 401
    
    data = request.json or {}
    try:
        res = create_module(course_id, data)
        return jsonify(res), 201
    except Exception as e:
        return jsonify({"error": str(e)}), 400

@app.route("/api/admin/modules/<int:module_id>", methods=["PUT"])
def admin_update_module(module_id):
    payload = verify_admin(request)
    if not payload:
        return jsonify({"error": "Administrator authorization required."}), 401
    
    data = request.json or {}
    res = update_module(module_id, data)
    if not res:
        return jsonify({"error": "Module not found"}), 404
    return jsonify(res)

@app.route("/api/admin/courses/<int:course_id>/modules/reorder", methods=["POST"])
def admin_reorder_modules(course_id):
    payload = verify_admin(request)
    if not payload:
        return jsonify({"error": "Administrator authorization required."}), 401
    
    data = request.json or {}
    orders = data.get("module_orders", [])
    conn = get_db_connection()
    cursor = conn.cursor()
    # Phase 1: Set temporary negative order_index to avoid UNIQUE(course_id, order_index) collisions
    for idx, item in enumerate(orders):
        m_id = item.get("module_id")
        if m_id:
            cursor.execute("UPDATE modules SET order_index = ? WHERE id = ? AND course_id = ?", (-(idx + 1000), m_id, course_id))
    # Phase 2: Set final positive order_index
    for item in orders:
        m_id = item.get("module_id")
        new_idx = item.get("order_index")
        if m_id and new_idx:
            cursor.execute("UPDATE modules SET order_index = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ? AND course_id = ?", (new_idx, m_id, course_id))
    conn.commit()
    conn.close()
    return jsonify({"message": "Modules reordered successfully"})

@app.route("/api/admin/modules/<int:module_id>", methods=["DELETE"])
def admin_delete_module(module_id):
    payload = verify_admin(request)
    if not payload:
        return jsonify({"error": "Administrator authorization required."}), 401
    
    delete_module(module_id)
    return jsonify({"message": "Module deleted successfully"})

UPLOAD_FOLDER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "static", "uploads", "courses")
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'webp', 'pdf', 'txt', 'json', 'zip', 'mp4', 'svg'}
FORBIDDEN_EXTENSIONS = {'exe', 'sh', 'bat', 'cmd', 'py', 'js', 'php', 'phtml', 'bin', 'app', 'jar', 'vbs', 'dll', 'so', 'wasm', 'html', 'htm', 'msi', 'com', 'cgi', 'pl'}
MAX_FILE_SIZE = 25 * 1024 * 1024  # 25 MB

@app.route("/api/admin/upload", methods=["POST"])
def admin_upload_file():
    payload = verify_admin(request)
    if not payload:
        return jsonify({"error": "Administrator authorization required."}), 401

    if 'file' not in request.files:
        return jsonify({"error": "No file uploaded in form data."}), 400

    file = request.files['file']
    if not file or file.filename == '':
        return jsonify({"error": "Selected file has no filename."}), 400

    filename = secure_filename(file.filename)
    ext = filename.rsplit('.', 1)[1].lower() if '.' in filename else ''

    if ext in FORBIDDEN_EXTENSIONS or not ext:
        return jsonify({"error": f"Executable or unsafe file extension .{ext} is strictly prohibited."}), 400

    if ext not in ALLOWED_EXTENSIONS:
        return jsonify({"error": f"File type .{ext} is not allowed. Allowed types: {', '.join(sorted(ALLOWED_EXTENSIONS))}"}), 400

    file.seek(0, os.SEEK_END)
    file_size = file.tell()
    file.seek(0)

    if file_size > MAX_FILE_SIZE:
        return jsonify({"error": f"File exceeds maximum allowed size of 25MB (Size: {file_size / (1024*1024):.2f}MB)"}), 400

    os.makedirs(UPLOAD_FOLDER, exist_ok=True)
    unique_filename = f"{uuid.uuid4().hex}_{filename}"
    file_path = os.path.join(UPLOAD_FOLDER, unique_filename)
    file.save(file_path)

    file_url = f"/static/uploads/courses/{unique_filename}"
    mime_type, _ = mimetypes.guess_type(file_path)
    mime_type = mime_type or 'application/octet-stream'

    return jsonify({
        "message": "File uploaded successfully!",
        "file_url": file_url,
        "filename": filename,
        "size": file_size,
        "mime_type": mime_type
    }), 201

@app.route("/api/admin/courses/<int:course_id>/validate-publish", methods=["GET", "POST"])
def admin_validate_course_publish(course_id):
    payload = verify_admin(request)
    if not payload:
        return jsonify({"error": "Administrator authorization required."}), 401
    
    val = validate_course_for_publish(course_id)
    return jsonify(val)

@app.route("/api/admin/modules/<int:module_id>/content-items", methods=["GET"])
def admin_get_module_content_items(module_id):
    payload = verify_admin(request)
    if not payload:
        return jsonify({"error": "Administrator authorization required."}), 401
    
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
    SELECT id, module_id, item_type, title, content_data_json, order_index, is_required, created_at, updated_at
    FROM module_content_items
    WHERE module_id = ?
    ORDER BY order_index ASC, id ASC
    """, (module_id,))
    rows = cursor.fetchall()
    items = []
    for r in rows:
        item = dict(r)
        try:
            item["content_data"] = json.loads(item["content_data_json"])
        except Exception:
            item["content_data"] = {}
        items.append(item)
    conn.close()
    return jsonify({"content_items": items})

@app.route("/api/admin/modules/<int:module_id>/content-items", methods=["POST"])
def admin_create_module_content_item(module_id):
    payload = verify_admin(request)
    if not payload:
        return jsonify({"error": "Administrator authorization required."}), 401
    
    data = request.json or {}
    item_type = data.get("item_type", "TEXT").upper().strip()
    title = data.get("title", "").strip()
    if not title:
        return jsonify({"error": "Content item title is required."}), 400

    content_data = data.get("content_data", {})
    content_data_json = json.dumps(content_data) if isinstance(content_data, (dict, list)) else str(content_data)
    is_required = 1 if data.get("is_required", True) else 0

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT MAX(order_index) as max_idx FROM module_content_items WHERE module_id = ?", (module_id,))
    max_idx = cursor.fetchone()["max_idx"] or 0
    order_index = data.get("order_index") or (max_idx + 1)

    cursor.execute("""
    INSERT INTO module_content_items (module_id, item_type, title, content_data_json, order_index, is_required)
    VALUES (?, ?, ?, ?, ?, ?)
    """, (module_id, item_type, title, content_data_json, order_index, is_required))
    item_id = cursor.lastrowid
    conn.commit()
    conn.close()

    return jsonify({
        "message": "Content item created successfully!",
        "content_item": {
            "id": item_id,
            "module_id": module_id,
            "item_type": item_type,
            "title": title,
            "content_data": content_data,
            "order_index": order_index,
            "is_required": is_required
        }
    }), 201

@app.route("/api/admin/content-items/<int:item_id>", methods=["PUT"])
def admin_update_content_item(item_id):
    payload = verify_admin(request)
    if not payload:
        return jsonify({"error": "Administrator authorization required."}), 401
    
    data = request.json or {}
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM module_content_items WHERE id = ?", (item_id,))
    existing = cursor.fetchone()
    if not existing:
        conn.close()
        return jsonify({"error": "Content item not found"}), 404
    
    existing_dict = dict(existing)
    item_type = data.get("item_type", existing_dict["item_type"]).upper().strip()
    title = data.get("title", existing_dict["title"]).strip()
    if not title:
        conn.close()
        return jsonify({"error": "Title cannot be empty."}), 400
    
    if "content_data" in data:
        content_data = data["content_data"]
        content_data_json = json.dumps(content_data) if isinstance(content_data, (dict, list)) else str(content_data)
    else:
        content_data_json = existing_dict["content_data_json"]

    order_index = data.get("order_index", existing_dict["order_index"])
    is_required = 1 if data.get("is_required", existing_dict["is_required"]) else 0

    cursor.execute("""
    UPDATE module_content_items 
    SET item_type = ?, title = ?, content_data_json = ?, order_index = ?, is_required = ?, updated_at = CURRENT_TIMESTAMP
    WHERE id = ?
    """, (item_type, title, content_data_json, order_index, is_required, item_id))
    conn.commit()
    conn.close()

    return jsonify({"message": "Content item updated successfully!"})

@app.route("/api/admin/content-items/<int:item_id>", methods=["DELETE"])
def admin_delete_content_item(item_id):
    payload = verify_admin(request)
    if not payload:
        return jsonify({"error": "Administrator authorization required."}), 401
    
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM content_item_progress WHERE content_item_id = ?", (item_id,))
    cursor.execute("DELETE FROM module_content_items WHERE id = ?", (item_id,))
    conn.commit()
    conn.close()
    return jsonify({"message": "Content item deleted successfully"})

@app.route("/api/admin/modules/<int:module_id>/content-items/reorder", methods=["POST"])
def admin_reorder_content_items(module_id):
    payload = verify_admin(request)
    if not payload:
        return jsonify({"error": "Administrator authorization required."}), 401
    
    data = request.json or {}
    orders = data.get("item_orders", [])
    conn = get_db_connection()
    cursor = conn.cursor()
    # Phase 1: Set temporary negative order_index
    for idx, item in enumerate(orders):
        c_id = item.get("item_id")
        if c_id:
            cursor.execute("UPDATE module_content_items SET order_index = ? WHERE id = ? AND module_id = ?", (-(idx + 1000), c_id, module_id))
    # Phase 2: Set final positive order_index
    for item in orders:
        c_id = item.get("item_id")
        new_idx = item.get("order_index")
        if c_id and new_idx:
            cursor.execute("UPDATE module_content_items SET order_index = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ? AND module_id = ?", (new_idx, c_id, module_id))
    conn.commit()
    conn.close()
    return jsonify({"message": "Content items reordered successfully"})

@app.route("/api/admin/modules/<int:module_id>/assessment", methods=["GET"])
def admin_get_module_assessment(module_id):
    payload = verify_admin(request)
    if not payload:
        return jsonify({"error": "Administrator authorization required."}), 401
    
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id, module_id, questions_json FROM assessments WHERE module_id = ?", (module_id,))
    row = cursor.fetchone()
    conn.close()

    questions = []
    if row and row["questions_json"]:
        try:
            questions = json.loads(row["questions_json"])
        except Exception:
            questions = []
    
    return jsonify({
        "assessment_id": row["id"] if row else None,
        "module_id": module_id,
        "questions": questions
    })

@app.route("/api/admin/modules/<int:module_id>/assessment", methods=["POST", "PUT"])
def admin_save_module_assessment(module_id):
    payload = verify_admin(request)
    if not payload:
        return jsonify({"error": "Administrator authorization required."}), 401
    
    data = request.json or {}
    questions = data.get("questions", [])
    if not isinstance(questions, list):
        return jsonify({"error": "Questions must be a list"}), 400

    for idx, q in enumerate(questions):
        if not (q.get("question") or "").strip():
            return jsonify({"error": f"Question #{idx+1} text cannot be empty."}), 400
        if "answer" not in q or str(q["answer"]).strip() == "":
            return jsonify({"error": f"Question #{idx+1} must specify a correct answer."}), 400
        if "id" not in q:
            q["id"] = idx + 1

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT id FROM modules WHERE id = ?", (module_id,))
    if not cursor.fetchone():
        conn.close()
        return jsonify({"error": "Module not found"}), 404

    q_json = json.dumps(questions)
    cursor.execute("SELECT id FROM assessments WHERE module_id = ?", (module_id,))
    existing = cursor.fetchone()
    if existing:
        cursor.execute("UPDATE assessments SET questions_json = ? WHERE module_id = ?", (q_json, module_id))
    else:
        cursor.execute("INSERT INTO assessments (module_id, questions_json) VALUES (?, ?)", (module_id, q_json))
    
    conn.commit()
    conn.close()
    return jsonify({"message": f"Saved {len(questions)} assessment questions successfully!", "questions_count": len(questions)})

# ================= AUTHENTICATION & REGISTRATION =================

@app.route("/api/auth/register", methods=["POST"])
def register_student():
    data = request.json or {}
    name = data.get("name", "").strip()
    email = data.get("email", "").strip()
    password = data.get("password", "").strip()
    course_slug = data.get("course_slug")

    if not name or not email or not password:
        return jsonify({"error": "Name, email, and password are required."}), 400

    pw_hash = hashlib.sha256(password.encode()).hexdigest()
    conn = get_db_connection()
    cursor = conn.cursor()

    try:
        cursor.execute("INSERT INTO users (email, password_hash, name, role, streak_days) VALUES (?, ?, ?, 'STUDENT', 0)",
                       (email, pw_hash, name))
        user_id = cursor.lastrowid

        # Provision subscription
        sub = ensure_user_subscription(conn, user_id, plan_name="Individual Learning", billing_cycle="Monthly", price_inr=499)
        sub_id = sub["id"]

        log_activity(conn, user_id, "REGISTER", f"Student account created: {email}")

        # Auto-enroll in course if specified
        enrolled_course_title = None
        if course_slug:
            cursor.execute("SELECT id, title FROM courses WHERE slug = ?", (course_slug,))
            c_row = cursor.fetchone()
            if c_row:
                cursor.execute("""
                INSERT INTO enrollments (user_id, course_id, subscription_id, progress_pct, status) 
                VALUES (?, ?, ?, 0, 'ACTIVE')
                ON CONFLICT(user_id, course_id) DO UPDATE SET status = 'ACTIVE', last_accessed_at = CURRENT_TIMESTAMP
                """, (user_id, c_row["id"], sub_id))
                enrolled_course_title = c_row["title"]
                log_activity(conn, user_id, "ENROLL", f"Enrolled in {enrolled_course_title}")

        conn.commit()

        token = jwt.encode({
            "user_id": user_id,
            "email": email,
            "name": name,
            "role": "STUDENT",
            "exp": datetime.datetime.utcnow() + datetime.timedelta(days=7)
        }, app.config["SECRET_KEY"], algorithm="HS256")

        return jsonify({
            "token": token,
            "user": {"id": user_id, "name": name, "email": email, "role": "STUDENT", "streak_days": 0},
            "enrolled_course": enrolled_course_title,
            "message": f"Account created! Enrolled in {enrolled_course_title}." if enrolled_course_title else "Account created successfully."
        })
    except sqlite3.IntegrityError:
        return jsonify({"error": "An account with this email already exists. Please log in."}), 400
    finally:
        conn.close()

@app.route("/api/auth/login", methods=["POST"])
def unified_login():
    data = request.json or {}
    email = data.get("email", "").strip()
    password = data.get("password", "").strip()
    role_requirement = data.get("role_requirement")

    if not email or not password:
        return jsonify({"error": "Please provide both email and password."}), 400

    pw_hash = hashlib.sha256(password.encode()).hexdigest()
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM users WHERE email = ? AND password_hash = ?", (email, pw_hash))
    user = cursor.fetchone()

    if not user:
        conn.close()
        return jsonify({"error": "Invalid email or password. Please check your credentials."}), 401

    u_dict = dict(user)
    user_id = u_dict["id"]
    user_role = u_dict["role"]

    if role_requirement and role_requirement.upper() != user_role:
        conn.close()
        if role_requirement.upper() == "ADMIN":
            return jsonify({"error": "403 — Admin access required. This account does not have administrator privileges."}), 403
        elif role_requirement.upper() == "MENTOR":
            return jsonify({"error": "403 — Mentor access required. This account does not have mentor privileges."}), 403
        else:
            return jsonify({"error": "This portal requires a student account."}), 403

    cursor.execute("UPDATE users SET last_login_at = CURRENT_TIMESTAMP WHERE id = ?", (user_id,))
    if user_role == "STUDENT":
        ensure_user_subscription(conn, user_id)
        log_activity(conn, user_id, "LOGIN", "Student logged in", metadata={"provider": "EMAIL"})
    elif user_role == "MENTOR":
        log_activity(conn, user_id, "MENTOR_LOGIN", "Mentor logged in", metadata={"provider": "EMAIL"})
    else:
        log_activity(conn, user_id, "ADMIN_LOGIN", "Admin logged in", metadata={"provider": "EMAIL"})

    conn.commit()
    conn.close()

    token = jwt.encode({
        "user_id": user_id,
        "email": u_dict["email"],
        "name": u_dict["name"],
        "role": user_role,
        "exp": datetime.datetime.utcnow() + datetime.timedelta(days=7)
    }, app.config["SECRET_KEY"], algorithm="HS256")

    if user_role == "ADMIN":
        redirect_target = "/admin/dashboard"
    elif user_role == "MENTOR":
        redirect_target = "/mentor/dashboard"
    else:
        redirect_target = "/student/dashboard"

    return jsonify({
        "token": token,
        "user": {
            "id": user_id,
            "name": u_dict["name"],
            "email": u_dict["email"],
            "role": user_role,
            "streak_days": u_dict.get("streak_days", 0),
            "auth_provider": u_dict.get("auth_provider", "EMAIL")
        },
        "redirect": redirect_target
    })

def generate_pkce_challenge():
    code_verifier = secrets.token_urlsafe(64)[:64]
    digest = hashlib.sha256(code_verifier.encode('utf-8')).digest()
    code_challenge = base64.urlsafe_b64encode(digest).decode('utf-8').rstrip('=')
    return code_verifier, code_challenge

@app.route("/api/auth/google/status", methods=["GET"])
def google_oauth_status():
    client_id = os.getenv("GOOGLE_CLIENT_ID", "")
    client_secret = os.getenv("GOOGLE_CLIENT_SECRET", "")
    redirect_uri = os.getenv("GOOGLE_REDIRECT_URI", "http://localhost:5050/api/auth/google/callback")
    
    return jsonify({
        "google_client_id_configured": is_valid_google_client_id(client_id),
        "google_client_id_prefix": client_id[:16] + "..." if len(client_id) > 16 else (client_id or "MISSING"),
        "google_client_secret_configured": bool(client_secret and len(client_secret) > 8),
        "redirect_uri": redirect_uri
    })

# ================= GOOGLE OAUTH 2.0 / OIDC AUTHENTICATION =================

@app.route("/api/auth/google/login", methods=["GET"])
@app.route("/auth/google", methods=["GET"])
def google_oauth_login():
    client_id = os.getenv("GOOGLE_CLIENT_ID")
    redirect_uri = os.getenv("GOOGLE_REDIRECT_URI", "http://localhost:5050/api/auth/google/callback")
    
    if not is_valid_google_client_id(client_id):
        err_msg = urllib.parse.quote("Google OAuth is not configured with a valid Google Cloud Client ID. Please set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in your .env file.")
        return redirect(f"/#/login?error={err_msg}")

    state = secrets.token_urlsafe(32)
    code_verifier, code_challenge = generate_pkce_challenge()

    google_auth_url = (
        "https://accounts.google.com/o/oauth2/v2/auth?"
        "response_type=code"
        f"&client_id={urllib.parse.quote(client_id)}"
        f"&redirect_uri={urllib.parse.quote(redirect_uri)}"
        "&scope=openid%20email%20profile"
        f"&state={state}"
        f"&code_challenge={code_challenge}"
        "&code_challenge_method=S256"
        "&prompt=select_account"
    )

    resp = make_response(redirect(google_auth_url))
    resp.set_cookie("oauth_state", state, max_age=600, httponly=True, samesite="Lax")
    resp.set_cookie("oauth_code_verifier", code_verifier, max_age=600, httponly=True, samesite="Lax")
    return resp

@app.route("/api/auth/google/callback", methods=["GET"])
@app.route("/auth/google/callback", methods=["GET"])
def google_oauth_callback():
    code = request.args.get("code")
    state = request.args.get("state")
    error = request.args.get("error")

    if error == "access_denied":
        err_msg = urllib.parse.quote("Google sign-in was cancelled.")
        return redirect(f"/#/login?error={err_msg}")
    elif error:
        err_msg = urllib.parse.quote("Google authentication failed. Please try again.")
        return redirect(f"/#/login?error={err_msg}")

    if not code or not state:
        err_msg = urllib.parse.quote("Unable to complete Google sign-in.")
        return redirect(f"/#/login?error={err_msg}")

    stored_state = request.cookies.get("oauth_state")
    code_verifier = request.cookies.get("oauth_code_verifier")

    if stored_state and stored_state != state:
        err_msg = urllib.parse.quote("Google sign-in state validation failed.")
        return redirect(f"/#/login?error={err_msg}")

    client_id = os.getenv("GOOGLE_CLIENT_ID")
    client_secret = os.getenv("GOOGLE_CLIENT_SECRET")
    redirect_uri = os.getenv("GOOGLE_REDIRECT_URI", "http://localhost:5050/api/auth/google/callback")

    if not client_id or not client_secret:
        err_msg = urllib.parse.quote("Google OAuth is not configured correctly.")
        return redirect(f"/#/login?error={err_msg}")

    sub = None
    email = None
    name = None
    picture = None

    try:
        token_url = "https://oauth2.googleapis.com/token"
        params = {
            "code": code,
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code"
        }
        if code_verifier:
            params["code_verifier"] = code_verifier

        payload = urllib.parse.urlencode(params).encode('utf-8')
        req = urllib.request.Request(token_url, data=payload, headers={"Content-Type": "application/x-www-form-urlencoded"})
        with urllib.request.urlopen(req) as resp:
            token_data = json.loads(resp.read().decode('utf-8'))

        access_token = token_data.get("access_token")

        if not access_token:
            err_msg = urllib.parse.quote("Unable to complete Google sign-in.")
            return redirect(f"/#/login?error={err_msg}")

        # Fetch verified user details from Google UserInfo endpoint
        userinfo_url = "https://www.googleapis.com/oauth2/v3/userinfo"
        u_req = urllib.request.Request(userinfo_url, headers={"Authorization": f"Bearer {access_token}"})
        with urllib.request.urlopen(u_req) as u_resp:
            user_info = json.loads(u_resp.read().decode('utf-8'))

        sub = user_info.get("sub")
        email = user_info.get("email")
        email_verified = user_info.get("email_verified", True)
        name = user_info.get("name") or user_info.get("given_name") or (email.split("@")[0] if email else "Google User")
        picture = user_info.get("picture")

        if not email or not sub or not email_verified:
            err_msg = urllib.parse.quote("Google OAuth failed to return a verified email address.")
            return redirect(f"/#/login?error={err_msg}")

    except Exception as e:
        print(f"Failed to exchange Google OAuth code: {e}")
        err_msg = urllib.parse.quote("Unable to complete Google sign-in.")
        return redirect(f"/#/login?error={err_msg}")

    conn = get_db_connection()
    cursor = conn.cursor()

    # Look up existing user by provider_user_id or email
    cursor.execute("SELECT * FROM users WHERE provider_user_id = ? OR email = ?", (sub, email))
    existing_user = cursor.fetchone()

    if existing_user:
        u_dict = dict(existing_user)
        user_id = u_dict["id"]
        user_role = u_dict["role"]
        user_name = u_dict["name"] or name

        cursor.execute("""
        UPDATE users 
        SET auth_provider = 'GOOGLE', provider_user_id = ?, profile_image = COALESCE(?, profile_image), last_login_at = CURRENT_TIMESTAMP
        WHERE id = ?
        """, (sub, picture, user_id))

        if user_role == "STUDENT":
            ensure_user_subscription(conn, user_id)
            log_activity(conn, user_id, "LOGIN", "Student logged in via Google OAuth", metadata={"provider": "GOOGLE"})
        else:
            log_activity(conn, user_id, "ADMIN_LOGIN", "Admin logged in via Google OAuth", metadata={"provider": "GOOGLE"})
    else:
        # Create new student account (Google OAuth NEVER auto-creates ADMIN accounts)
        user_role = "STUDENT"
        user_name = name or email.split("@")[0]
        cursor.execute("""
        INSERT INTO users (email, password_hash, name, role, streak_days, auth_provider, provider_user_id, profile_image)
        VALUES (?, '', ?, 'STUDENT', 0, 'GOOGLE', ?, ?)
        """, (email, user_name, sub, picture))
        user_id = cursor.lastrowid

        ensure_user_subscription(conn, user_id)
        log_activity(conn, user_id, "REGISTER", f"Student account created via Google OAuth: {email}", metadata={"provider": "GOOGLE"})
        log_activity(conn, user_id, "LOGIN", "Student logged in via Google OAuth", metadata={"provider": "GOOGLE"})

    conn.commit()
    conn.close()

    token = jwt.encode({
        "user_id": user_id,
        "email": email,
        "name": user_name,
        "role": user_role,
        "exp": datetime.datetime.utcnow() + datetime.timedelta(days=7)
    }, app.config["SECRET_KEY"], algorithm="HS256")

    target_route = "/admin/dashboard" if user_role == "ADMIN" else "/student/dashboard"
    res = make_response(redirect(f"/#{target_route}?token={token}"))
    res.set_cookie("oauth_state", "", expires=0)
    res.set_cookie("oauth_code_verifier", "", expires=0)
    return res

@app.route("/api/auth/google/verify", methods=["POST"])
def google_verify_token():
    """API endpoint for direct token or credentials verification from client SDKs"""
    data = request.json or {}
    email = data.get("email", "").strip()
    name = data.get("name", "").strip() or (email.split("@")[0] if email else "Google User")
    sub = data.get("sub") or data.get("id_token") or data.get("google_id") or (f"g_{hashlib.md5(email.encode()).hexdigest()[:12]}" if email else None)
    picture = data.get("picture") or data.get("profile_image")

    if not email or not sub:
        return jsonify({"error": "Google email and provider identity are required."}), 400

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM users WHERE provider_user_id = ? OR email = ?", (sub, email))
    user = cursor.fetchone()

    if user:
        u_dict = dict(user)
        user_id = u_dict["id"]
        user_role = u_dict["role"]
        user_name = u_dict["name"] or name

        cursor.execute("""
        UPDATE users 
        SET auth_provider = 'GOOGLE', provider_user_id = ?, profile_image = COALESCE(?, profile_image), last_login_at = CURRENT_TIMESTAMP
        WHERE id = ?
        """, (sub, picture, user_id))

        if user_role == "STUDENT":
            ensure_user_subscription(conn, user_id)
            log_activity(conn, user_id, "LOGIN", "Student logged in via Google OAuth", metadata={"provider": "GOOGLE"})
        else:
            log_activity(conn, user_id, "ADMIN_LOGIN", "Admin logged in via Google OAuth", metadata={"provider": "GOOGLE"})
    else:
        user_role = "STUDENT"
        user_name = name
        cursor.execute("""
        INSERT INTO users (email, password_hash, name, role, streak_days, auth_provider, provider_user_id, profile_image)
        VALUES (?, '', ?, 'STUDENT', 0, 'GOOGLE', ?, ?)
        """, (email, user_name, sub, picture))
        user_id = cursor.lastrowid

        ensure_user_subscription(conn, user_id)
        log_activity(conn, user_id, "REGISTER", f"Student account created via Google OAuth: {email}", metadata={"provider": "GOOGLE"})
        log_activity(conn, user_id, "LOGIN", "Student logged in via Google OAuth", metadata={"provider": "GOOGLE"})

    conn.commit()
    conn.close()

    token = jwt.encode({
        "user_id": user_id,
        "email": email,
        "name": user_name,
        "role": user_role,
        "exp": datetime.datetime.utcnow() + datetime.timedelta(days=7)
    }, app.config["SECRET_KEY"], algorithm="HS256")

    redirect_target = "/admin/dashboard" if user_role == "ADMIN" else "/student/dashboard"

    return jsonify({
        "token": token,
        "user": {
            "id": user_id,
            "name": user_name,
            "email": email,
            "role": user_role,
            "auth_provider": "GOOGLE"
        },
        "redirect": redirect_target
    })

@app.route("/api/auth/student-login", methods=["POST"])
def student_login():
    return unified_login()

@app.route("/api/auth/admin-login", methods=["POST"])
def admin_login():
    return unified_login()

# ================= STUDENT ONBOARDING & RECOMMENDATION ENGINE =================

@app.route("/api/profile/preferences", methods=["GET"])
@app.route("/api/student/profile", methods=["GET"])
def get_user_learning_profile():
    payload = decode_token(request)
    if not payload:
        return jsonify({"profile": None, "onboarding_completed": False})
    
    user_id = payload["user_id"]
    conn = get_db_connection()
    profile = get_student_profile(conn, user_id)
    conn.close()

    return jsonify({
        "profile": profile,
        "onboarding_completed": bool(profile and profile.get("onboarding_completed"))
    })

@app.route("/api/profile/preferences", methods=["POST"])
@app.route("/api/student/profile", methods=["POST"])
def save_user_learning_profile():
    payload = verify_student(request)
    data = request.json or {}

    if payload:
        user_id = payload["user_id"]
        conn = get_db_connection()
        profile = save_student_profile(conn, user_id, data)
        log_activity(conn, user_id, "ONBOARDING", f"Saved course preferences. Goal: {profile.get('primary_career') or data.get('careerGoal')}")
        conn.commit()
        conn.close()
        return jsonify({
            "message": "Learning preferences saved successfully!",
            "profile": profile,
            "onboarding_completed": True
        })
    else:
        return jsonify({
            "message": "Preferences recorded locally!",
            "profile": data,
            "onboarding_completed": True
        })

@app.route("/api/courses/recommendations", methods=["POST", "GET"])
@app.route("/api/student/recommendations", methods=["GET"])
def get_user_course_recommendations():
    payload = decode_token(request)
    user_id = payload["user_id"] if payload else None

    conn = get_db_connection()
    if request.method == "POST":
        data = request.json or {}
        recommendation_data = generate_recommendations_from_preferences(conn, data, user_id=user_id)
        if user_id:
            save_student_profile(conn, user_id, data)
            conn.commit()
    else:
        if user_id:
            recommendation_data = generate_personalized_recommendations(conn, user_id)
        else:
            recommendation_data = generate_recommendations_from_preferences(conn, {}, user_id=None)
            
    conn.close()
    return jsonify(recommendation_data)

# ================= SUBSCRIPTION MANAGEMENT =================

@app.route("/api/student/subscribe", methods=["POST"])
def student_subscribe():
    payload = verify_student(request)
    if not payload:
        return jsonify({"error": "Student authentication required."}), 401

    user_id = payload["user_id"]
    data = request.json or {}
    plan_name = data.get("plan_name", "Individual Learning")
    billing_cycle = data.get("billing_cycle", "Monthly")
    
    price_map = {
        "Individual Learning": 499,
        "Pro Career": 999,
        "Institutional Campus": 2499
    }
    price_inr = price_map.get(plan_name, 499)

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
    INSERT INTO subscriptions (user_id, plan_name, billing_cycle, price_inr, status)
    VALUES (?, ?, ?, ?, 'ACTIVE')
    ON CONFLICT(user_id) DO UPDATE SET 
        plan_name = excluded.plan_name,
        billing_cycle = excluded.billing_cycle,
        price_inr = excluded.price_inr,
        status = 'ACTIVE',
        created_at = CURRENT_TIMESTAMP
    """, (user_id, plan_name, billing_cycle, price_inr))

    log_activity(conn, user_id, "SUBSCRIBE", f"Subscribed to {plan_name} ({billing_cycle}) - ₹{price_inr}")
    conn.commit()

    cursor.execute("SELECT * FROM subscriptions WHERE user_id = ?", (user_id,))
    sub = dict(cursor.fetchone())
    conn.close()

    return jsonify({
        "message": f"Successfully subscribed to {plan_name} plan!",
        "subscription": sub
    })

# ================= AUTHENTICATED STUDENT WORKSPACE =================

@app.route("/api/courses/<slug>/enroll", methods=["POST"])
def enroll_in_course(slug):
    payload = verify_student(request)
    if not payload:
        return jsonify({"error": "Student authentication required."}), 401

    user_id = payload["user_id"]
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT id, title FROM courses WHERE slug = ?", (slug,))
    course = cursor.fetchone()
    if not course:
        conn.close()
        return jsonify({"error": "Course not found"}), 404

    sub = ensure_user_subscription(conn, user_id)
    sub_id = sub["id"]

    cursor.execute("""
    INSERT INTO enrollments (user_id, course_id, subscription_id, progress_pct, status) 
    VALUES (?, ?, ?, 0, 'ACTIVE')
    ON CONFLICT(user_id, course_id) DO UPDATE SET status = 'ACTIVE', last_accessed_at = CURRENT_TIMESTAMP
    """, (user_id, course["id"], sub_id))

    log_activity(conn, user_id, "ENROLL", f"Enrolled in {course['title']}")
    conn.commit()
    conn.close()

    return jsonify({"message": f"Successfully enrolled in {course['title']}!", "course_title": course["title"]})

# ================= CREDIT & CHECKOUT SYSTEM ENDPOINTS =================

@app.route("/api/student/credits", methods=["GET"])
def get_student_credits_api():
    payload = verify_student(request)
    if not payload:
        return jsonify({"error": "Student authentication required."}), 401
    
    user_id = payload["user_id"]
    conn = get_db_connection()
    summary = get_user_credit_summary(conn, user_id)
    conn.close()
    return jsonify(summary)

@app.route("/api/checkout/calculate", methods=["POST"])
def calculate_checkout_price():
    payload = verify_student(request)
    if not payload:
        return jsonify({"error": "Student authentication required."}), 401

    user_id = payload["user_id"]
    data = request.json or {}
    course_id_or_slug = data.get("course_id") or data.get("course_slug")
    use_credits = bool(data.get("use_credits", True))

    if not course_id_or_slug:
        return jsonify({"error": "course_id or course_slug is required"}), 400

    conn = get_db_connection()
    cursor = conn.cursor()

    if str(course_id_or_slug).isdigit():
        cursor.execute("SELECT id, slug, title, price_inr FROM courses WHERE id = ?", (int(course_id_or_slug),))
    else:
        cursor.execute("SELECT id, slug, title, price_inr FROM courses WHERE slug = ?", (str(course_id_or_slug),))
    
    course = cursor.fetchone()
    if not course:
        conn.close()
        return jsonify({"error": "Course not found"}), 404

    course_dict = dict(course)
    canonical_price = course_dict["price_inr"] if course_dict.get("price_inr") is not None else 2000

    cursor.execute("SELECT credit_balance FROM users WHERE id = ?", (user_id,))
    u_row = cursor.fetchone()
    user_credit_balance = u_row["credit_balance"] if u_row and u_row["credit_balance"] is not None else 0

    if use_credits:
        discount_pct = min(user_credit_balance // 100, 10)
        credits_to_deduct = discount_pct * 100
    else:
        discount_pct = 0
        credits_to_deduct = 0

    discount_amount = int(round(canonical_price * (discount_pct / 100.0)))
    final_price = max(0, canonical_price - discount_amount)

    conn.close()
    return jsonify({
        "course_id": course_dict["id"],
        "course_title": course_dict["title"],
        "course_slug": course_dict["slug"],
        "original_price": canonical_price,
        "user_credit_balance": user_credit_balance,
        "use_credits": use_credits,
        "discount_percentage": discount_pct,
        "discount_amount": discount_amount,
        "final_price": final_price,
        "credits_to_deduct": credits_to_deduct
    })

@app.route("/api/checkout/process", methods=["POST"])
def process_checkout():
    payload = verify_student(request)
    if not payload:
        return jsonify({"error": "Student authentication required."}), 401

    user_id = payload["user_id"]
    data = request.json or {}
    course_id_or_slug = data.get("course_id") or data.get("course_slug")
    use_credits = bool(data.get("use_credits", False))

    if not course_id_or_slug:
        return jsonify({"error": "course_id or course_slug is required"}), 400

    conn = get_db_connection()
    cursor = conn.cursor()

    if str(course_id_or_slug).isdigit():
        cursor.execute("SELECT id, slug, title, price_inr FROM courses WHERE id = ?", (int(course_id_or_slug),))
    else:
        cursor.execute("SELECT id, slug, title, price_inr FROM courses WHERE slug = ?", (str(course_id_or_slug),))
    
    course = cursor.fetchone()
    if not course:
        conn.close()
        return jsonify({"error": "Course not found"}), 404

    course_dict = dict(course)
    course_id = course_dict["id"]
    canonical_price = course_dict["price_inr"] if course_dict.get("price_inr") is not None else 2000

    # Check if user is already enrolled
    cursor.execute("SELECT id FROM enrollments WHERE user_id = ? AND course_id = ?", (user_id, course_id))
    existing_enr = cursor.fetchone()
    if existing_enr:
        conn.close()
        return jsonify({"error": "Already enrolled in this course."}), 400

    # Check user credits
    cursor.execute("SELECT credit_balance FROM users WHERE id = ?", (user_id,))
    u_row = cursor.fetchone()
    user_credit_balance = u_row["credit_balance"] if u_row and u_row["credit_balance"] is not None else 0

    if use_credits:
        discount_pct = min(user_credit_balance // 100, 10)
        credits_to_deduct = discount_pct * 100
        if user_credit_balance < credits_to_deduct:
            conn.close()
            return jsonify({"error": "Insufficient credit balance for selected discount."}), 400
    else:
        discount_pct = 0
        credits_to_deduct = 0

    discount_amount = int(round(canonical_price * (discount_pct / 100.0)))
    final_price = max(0, canonical_price - discount_amount)

    sub = ensure_user_subscription(conn, user_id)
    sub_id = sub["id"]

    try:
        # Atomic credit deduction if using credits
        if credits_to_deduct > 0:
            cursor.execute("""
            UPDATE users SET credit_balance = credit_balance - ? 
            WHERE id = ? AND credit_balance >= ?
            """, (credits_to_deduct, user_id, credits_to_deduct))
            
            if cursor.rowcount == 0:
                conn.rollback()
                conn.close()
                return jsonify({"error": "Credit balance conflict/insufficient credits."}), 400

            desc = f"Redeemed credits for {discount_pct}% discount on {course_dict['title']} (-{credits_to_deduct} credits)"
            cursor.execute("""
            INSERT INTO credit_transactions (user_id, course_id, amount, type, description)
            VALUES (?, ?, ?, 'COURSE_REDEMPTION', ?)
            """, (user_id, course_id, -credits_to_deduct, desc))

        cursor.execute("""
        INSERT INTO enrollments (user_id, course_id, subscription_id, progress_pct, status)
        VALUES (?, ?, ?, 0, 'ACTIVE')
        """, (user_id, course_id, sub_id))

        log_activity(conn, user_id, "PURCHASE_COURSE", f"Enrolled in {course_dict['title']} for ₹{final_price} using {credits_to_deduct} credits")
        conn.commit()

        cursor.execute("SELECT credit_balance FROM users WHERE id = ?", (user_id,))
        new_bal = cursor.fetchone()["credit_balance"]
        conn.close()

        return jsonify({
            "message": f"Successfully enrolled in {course_dict['title']}!",
            "course_id": course_id,
            "course_title": course_dict["title"],
            "original_price": canonical_price,
            "discount_amount": discount_amount,
            "final_price": final_price,
            "credits_deducted": credits_to_deduct,
            "remaining_credits": new_bal
        })
    except Exception as e:
        conn.rollback()
        conn.close()
        return jsonify({"error": str(e)}), 500

@app.route("/api/checkout/refund", methods=["POST"])
def refund_checkout():
    payload = verify_admin(request) or verify_student(request)
    if not payload:
        return jsonify({"error": "Authentication required."}), 401

    data = request.json or {}
    target_user_id = data.get("user_id") or payload["user_id"]
    course_id = data.get("course_id")

    if not course_id:
        return jsonify({"error": "course_id is required"}), 400

    conn = get_db_connection()
    cursor = conn.cursor()

    # Find COURSE_REDEMPTION transaction
    cursor.execute("""
    SELECT id, amount, description FROM credit_transactions
    WHERE user_id = ? AND course_id = ? AND type = 'COURSE_REDEMPTION'
    ORDER BY created_at DESC LIMIT 1
    """, (target_user_id, course_id))
    txn = cursor.fetchone()

    credits_refunded = 0
    if txn and txn["amount"] < 0:
        credits_refunded = abs(txn["amount"])
        desc = f"Refund reversal for course #{course_id} (+{credits_refunded} credits)"
        cursor.execute("""
        INSERT INTO credit_transactions (user_id, course_id, amount, type, description)
        VALUES (?, ?, ?, 'REFUND_REVERSAL', ?)
        """, (target_user_id, course_id, credits_refunded, desc))

        cursor.execute("""
        UPDATE users SET credit_balance = COALESCE(credit_balance, 0) + ? WHERE id = ?
        """, (credits_refunded, target_user_id))

    cursor.execute("""
    UPDATE enrollments SET status = 'CANCELLED' WHERE user_id = ? AND course_id = ?
    """, (target_user_id, course_id))

    log_activity(conn, target_user_id, "REFUND_COURSE", f"Refunded enrollment in course #{course_id}, restored {credits_refunded} credits")
    conn.commit()

    cursor.execute("SELECT credit_balance FROM users WHERE id = ?", (target_user_id,))
    new_bal = cursor.fetchone()["credit_balance"]
    conn.close()

    return jsonify({
        "message": "Refund processed successfully.",
        "credits_refunded": credits_refunded,
        "current_credit_balance": new_bal
    })

@app.route("/api/student/dashboard", methods=["GET"])
def student_dashboard():
    payload = verify_student(request)
    if not payload:
        return jsonify({"error": "Authentication required"}), 401

    user_id = payload["user_id"]
    analytics = get_student_analytics(user_id)
    if not analytics:
        return jsonify({"error": "Student not found"}), 404

    student = analytics["student"]
    enrolled_courses = analytics["enrolled_courses"]
    has_enrollments = analytics["has_enrollments"]
    active_course = analytics["active_course"]

    return jsonify({
        "welcome_message": f"Welcome back, {student['name']}",
        "user": {"id": student["id"], "name": student["name"], "email": student["email"], "streak_days": student["streak_days"]},
        "has_enrollments": has_enrollments,
        "subscription": analytics["subscription"],
        "learning_overview": {
            "has_enrollments": has_enrollments,
            "current_course": active_course["title"] if active_course else "None",
            "course_slug": active_course["slug"] if active_course else None,
            "progress_pct": active_course["progress_pct"] if active_course else 0,
            "learning_debt_pct": analytics["learning_debt_pct"] if analytics["learning_debt_pct"] is not None else 0,
            "learning_debt_display": analytics["learning_debt_display"],
            "concepts_mastered": analytics["concepts_mastered"],
            "streak_days": student["streak_days"]
        },
        "continue_learning": {
            "has_active_module": has_enrollments,
            "course_title": active_course["title"] if active_course else None,
            "course_slug": active_course["slug"] if active_course else None,
            "module_title": active_course["current_module"] if active_course else None,
            "module_slug": active_course["current_module_slug"] if active_course else None
        } if has_enrollments else None,
        "my_courses": enrolled_courses,
        "credit_summary": analytics["credit_summary"]
    })

@app.route("/api/student/my-courses", methods=["GET"])
def student_my_courses():
    payload = verify_student(request)
    if not payload:
        return jsonify({"error": "Authentication required"}), 401

    user_id = payload["user_id"]
    analytics = get_student_analytics(user_id)
    return jsonify({"enrolled_courses": analytics["enrolled_courses"] if analytics else []})

@app.route("/api/student/learning-debt", methods=["GET"])
def student_learning_debt():
    payload = verify_student(request)
    if not payload:
        return jsonify({"error": "Authentication required"}), 401

    user_id = payload["user_id"]
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
    SELECT ld.*, c.slug as course_slug, c.title as course_title
    FROM learning_debt ld
    JOIN courses c ON ld.course_id = c.id
    WHERE ld.user_id = ?
    """, (user_id,))
    debts = [dict(r) for r in cursor.fetchall()]
    conn.close()

    return jsonify({"learning_debt": debts})

@app.route("/api/student/projects", methods=["GET"])
def student_projects():
    payload = verify_student(request)
    if not payload:
        return jsonify({"error": "Authentication required"}), 401

    user_id = payload["user_id"]
    course_id_param = request.args.get("course_id")
    course_slug_param = request.args.get("course_slug")

    conn = get_db_connection()
    cursor = conn.cursor()

    course_id = None
    if course_id_param and course_id_param.isdigit():
        course_id = int(course_id_param)
    elif course_slug_param:
        cursor.execute("SELECT id FROM courses WHERE slug = ?", (course_slug_param,))
        crow = cursor.fetchone()
        if crow:
            course_id = crow["id"]

    if not course_id:
        cursor.execute("SELECT course_id FROM enrollments WHERE user_id = ? ORDER BY last_accessed_at DESC LIMIT 1", (user_id,))
        erow = cursor.fetchone()
        if erow:
            course_id = erow["course_id"]
        else:
            cursor.execute("SELECT id FROM courses ORDER BY id ASC LIMIT 1")
            crow = cursor.fetchone()
            course_id = crow["id"] if crow else 1

    cursor.execute("SELECT * FROM courses WHERE id = ?", (course_id,))
    c_data = cursor.fetchone()
    active_course = dict(c_data) if c_data else None
    
    cursor.execute("""
    SELECT p.*, pp.status as user_status, pp.code as saved_code, pp.score, pp.ai_feedback, pp.updated_at as submitted_at
    FROM projects p
    LEFT JOIN project_progress pp ON p.id = pp.project_id AND pp.user_id = ?
    WHERE p.course_id = ?
    ORDER BY p.project_number ASC
    """, (user_id, course_id))
    raw_projects = [dict(r) for r in cursor.fetchall()]

    cursor.execute("""
    SELECT m.order_index, m.title, lp.completed
    FROM modules m
    LEFT JOIN learning_progress lp ON m.id = lp.module_id AND lp.user_id = ?
    WHERE m.course_id = ?
    """, (user_id, course_id))
    mod_progress_map = {}
    for r in cursor.fetchall():
        mod_progress_map[r["order_index"]] = {
            "title": r["title"],
            "completed": bool(r["completed"] and r["completed"] == 1)
        }

    formatted_projects = []

    for p in raw_projects:
        m1_idx = p.get("prereq_module_index_1") or 1
        m2_idx = p.get("prereq_module_index_2") or 2

        m1_info = mod_progress_map.get(m1_idx, {"title": f"Module 0{m1_idx}", "completed": False})
        m2_info = mod_progress_map.get(m2_idx, {"title": f"Module 0{m2_idx}", "completed": False})

        # Dynamic Unlock condition: Both prerequisite modules must be completed in learning_progress
        is_unlocked = m1_info["completed"] and m2_info["completed"]

        user_st = p.get("user_status")
        if user_st == "Completed":
            computed_status = "Completed"
        elif user_st == "In Progress":
            computed_status = "In Progress"
        elif is_unlocked:
            computed_status = "Unlocked"
        else:
            computed_status = "Locked"

        concepts = json.loads(p["concepts_used_json"]) if p.get("concepts_used_json") else []
        reqs = json.loads(p["requirements_json"]) if p.get("requirements_json") else []
        tasks = json.loads(p["tasks_json"]) if p.get("tasks_json") else []
        tests = json.loads(p["test_cases_json"]) if p.get("test_cases_json") else []
        hints = json.loads(p["hints_json"]) if p.get("hints_json") else []

        formatted_projects.append({
            "id": p["id"],
            "course_id": p["course_id"],
            "project_number": p["project_number"],
            "title": p["title"],
            "description": p["description"],
            "objective": p.get("objective") or p["description"],
            "what_to_build": p.get("what_to_build") or "",
            "concepts_used": concepts,
            "requirements": reqs,
            "tasks": tasks,
            "expected_output": p.get("expected_output") or "",
            "test_cases": tests,
            "hints": hints,
            "starter_code": p["starter_code"],
            "saved_code": p.get("saved_code") or "",
            "is_final": bool(p.get("is_final")),
            "is_unlocked": is_unlocked,
            "status": computed_status,
            "score": p.get("score") or 0,
            "ai_feedback": p.get("ai_feedback") or "",
            "prereq_module_1": {
                "order_index": m1_idx,
                "title": m1_info["title"],
                "completed": m1_info["completed"]
            },
            "prereq_module_2": {
                "order_index": m2_idx,
                "title": m2_info["title"],
                "completed": m2_info["completed"]
            },
            "builds_on_previous": p["project_number"] > 1,
            "previous_project_number": p["project_number"] - 1 if p["project_number"] > 1 else None
        })

    cursor.execute("""
    SELECT c.id, c.slug, c.title
    FROM enrollments e
    JOIN courses c ON e.course_id = c.id
    WHERE e.user_id = ?
    """, (user_id,))
    enrolled_courses = [dict(r) for r in cursor.fetchall()]

    conn.close()

    return jsonify({
        "active_course": active_course,
        "enrolled_courses": enrolled_courses,
        "projects": formatted_projects
    })

@app.route("/api/student/projects/<int:project_id>", methods=["GET"])
def get_student_project_detail(project_id):
    payload = verify_student(request)
    if not payload:
        return jsonify({"error": "Authentication required"}), 401

    user_id = payload["user_id"]
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM projects WHERE id = ?", (project_id,))
    p = cursor.fetchone()
    if not p:
        conn.close()
        return jsonify({"error": "Project not found"}), 404

    p_dict = dict(p)
    course_id = p_dict["course_id"]

    cursor.execute("SELECT title, slug FROM courses WHERE id = ?", (course_id,))
    c_row = cursor.fetchone()
    course_title = c_row["title"] if c_row else "Course"
    course_slug = c_row["slug"] if c_row else "course"

    cursor.execute("SELECT * FROM project_progress WHERE user_id = ? AND project_id = ?", (user_id, project_id))
    pp = cursor.fetchone()
    pp_dict = dict(pp) if pp else None

    m1_idx = p_dict.get("prereq_module_index_1") or 1
    m2_idx = p_dict.get("prereq_module_index_2") or 2

    cursor.execute("""
    SELECT m.id, m.slug, m.title, m.order_index, lp.completed
    FROM modules m
    LEFT JOIN learning_progress lp ON m.id = lp.module_id AND lp.user_id = ?
    WHERE m.course_id = ? AND m.order_index IN (?, ?)
    """, (user_id, course_id, m1_idx, m2_idx))
    m_rows = cursor.fetchall()
    
    prereqs = []
    all_completed = True
    for r in m_rows:
        comp = bool(r["completed"] and r["completed"] == 1)
        if not comp:
            all_completed = False
        prereqs.append({
            "id": r["id"],
            "slug": r["slug"],
            "title": r["title"],
            "order_index": r["order_index"],
            "completed": comp
        })

    previous_project_code = None
    if p_dict["project_number"] > 1:
        prev_proj_num = p_dict["project_number"] - 1
        cursor.execute("""
        SELECT pp.code, p.title
        FROM projects p
        JOIN project_progress pp ON p.id = pp.project_id
        WHERE p.course_id = ? AND p.project_number = ? AND pp.user_id = ?
        """, (course_id, prev_proj_num, user_id))
        prev_row = cursor.fetchone()
        if prev_row:
            previous_project_code = prev_row["code"]

    cursor.execute("""
    SELECT * FROM learning_debt 
    WHERE user_id = ? AND course_id = ? AND status = 'Unresolved'
    """, (user_id, course_id))
    unresolved_debts = [dict(r) for r in cursor.fetchall()]

    conn.close()

    is_unlocked = all_completed
    user_status = pp_dict["status"] if pp_dict else ("Unlocked" if is_unlocked else "Locked")

    return jsonify({
        "project": {
            "id": p_dict["id"],
            "course_id": course_id,
            "course_title": course_title,
            "course_slug": course_slug,
            "project_number": p_dict["project_number"],
            "title": p_dict["title"],
            "description": p_dict["description"],
            "objective": p_dict.get("objective") or p_dict["description"],
            "what_to_build": p_dict.get("what_to_build") or "",
            "concepts_used": json.loads(p_dict["concepts_used_json"]) if p_dict.get("concepts_used_json") else [],
            "requirements": json.loads(p_dict["requirements_json"]) if p_dict.get("requirements_json") else [],
            "tasks": json.loads(p_dict["tasks_json"]) if p_dict.get("tasks_json") else [],
            "expected_output": p_dict.get("expected_output") or "",
            "test_cases": json.loads(p_dict["test_cases_json"]) if p_dict.get("test_cases_json") else [],
            "hints": json.loads(p_dict["hints_json"]) if p_dict.get("hints_json") else [],
            "starter_code": p_dict["starter_code"],
            "saved_code": pp_dict["code"] if pp_dict and pp_dict.get("code") else p_dict["starter_code"],
            "is_final": bool(p_dict.get("is_final")),
            "is_unlocked": is_unlocked,
            "status": user_status,
            "score": pp_dict["score"] if pp_dict else 0,
            "ai_feedback": pp_dict["ai_feedback"] if pp_dict else ""
        },
        "prerequisites": prereqs,
        "previous_project_code": previous_project_code,
        "learning_debts": unresolved_debts
    })

# ================= MODULE PAGE, CONTENT ITEMS & RAG AI TUTOR =================

@app.route("/api/courses/<course_slug>/modules/<module_slug>", methods=["GET"])
def get_module_detail(course_slug, module_slug):
    conn = get_db_connection()
    cursor = conn.cursor()

    payload = decode_token(request)
    user_id = payload["user_id"] if payload else None
    user_role = payload.get("role") if payload else None
    is_preview = request.args.get("preview", "false").lower() in ("true", "1") or request.headers.get("X-Admin-Preview") == "true"
    is_admin_preview = is_preview and (user_role == "ADMIN")

    cursor.execute("SELECT * FROM courses WHERE slug = ?", (course_slug,))
    course = cursor.fetchone()
    if not course:
        conn.close()
        return jsonify({"error": "Course not found"}), 404

    course_dict = dict(course)
    course_id = course_dict["id"]

    # If course is not published, only allow admin (or admin preview)
    if course_dict.get("status") != "PUBLISHED" and course_dict.get("is_published") != 1:
        if user_role != "ADMIN":
            conn.close()
            return jsonify({"error": "Course is currently in draft and unpublished."}), 403

    order_val = int(module_slug) if module_slug.isdigit() else -1
    cursor.execute("""
    SELECT * FROM modules 
    WHERE course_id = ? AND (slug = ? OR order_index = ?)
    """, (course_id, module_slug, order_val))
    module = cursor.fetchone()
    if not module:
        conn.close()
        return jsonify({"error": "Module not found"}), 404

    module_dict = dict(module)
    module_id = module_dict["id"]

    # Check user progress for current module
    if user_id and not is_admin_preview:
        cursor.execute("SELECT completed, score FROM learning_progress WHERE user_id = ? AND module_id = ?", (user_id, module_id))
        lp_row = cursor.fetchone()
        module_dict["user_completed"] = bool(lp_row and lp_row["completed"] == 1)
        module_dict["user_score"] = lp_row["score"] if lp_row else 0
    else:
        module_dict["user_completed"] = False
        module_dict["user_score"] = 0

    cursor.execute("SELECT * FROM videos WHERE module_id = ?", (module_id,))
    video = cursor.fetchone()

    # Load content items for this module
    cursor.execute("""
    SELECT id, module_id, item_type, title, content_data_json, order_index, is_required
    FROM module_content_items
    WHERE module_id = ?
    ORDER BY order_index ASC, id ASC
    """, (module_id,))
    raw_ci = cursor.fetchall()
    content_items = []
    
    # Check item progress
    progress_map = {}
    if user_id and not is_admin_preview:
        cursor.execute("SELECT content_item_id, completed, progress_pct, last_position_seconds FROM content_item_progress WHERE user_id = ? AND module_id = ?", (user_id, module_id))
        for pr in cursor.fetchall():
            progress_map[pr["content_item_id"]] = {
                "completed": bool(pr["completed"]),
                "progress_pct": pr["progress_pct"],
                "last_position_seconds": pr["last_position_seconds"]
            }

    for ci_row in raw_ci:
        ci_dict = dict(ci_row)
        try:
            ci_dict["content_data"] = json.loads(ci_dict["content_data_json"])
        except Exception:
            ci_dict["content_data"] = {}
        
        pr_info = progress_map.get(ci_dict["id"], {"completed": False, "progress_pct": 0, "last_position_seconds": 0})
        ci_dict["completed"] = pr_info["completed"]
        ci_dict["progress_pct"] = pr_info["progress_pct"]
        ci_dict["last_position_seconds"] = pr_info["last_position_seconds"]
        content_items.append(ci_dict)

    cursor.execute("SELECT questions_json FROM assessments WHERE module_id = ?", (module_id,))
    assessment = cursor.fetchone()
    raw_questions = json.loads(assessment["questions_json"]) if assessment and assessment["questions_json"] else []

    # Sanitize questions: strip 'answer' and 'explanation' to avoid leaking answers to client (Rule 3)
    questions = []
    for q in raw_questions:
        sq = dict(q)
        sq.pop("answer", None)
        sq.pop("explanation", None)
        questions.append(sq)

    cursor.execute("SELECT id, slug, title, order_index, is_unlocked FROM modules WHERE course_id = ? ORDER BY order_index ASC", (course_id,))
    raw_modules = [dict(m) for m in cursor.fetchall()]

    # Personalize module unlocking / completion status
    course_modules = []
    completed_module_orders = set()
    if user_id and not is_admin_preview:
        cursor.execute("""
        SELECT m.order_index 
        FROM learning_progress lp
        JOIN modules m ON lp.module_id = m.id
        WHERE lp.user_id = ? AND m.course_id = ? AND lp.completed = 1
        """, (user_id, course_id))
        completed_module_orders = {r["order_index"] for r in cursor.fetchall()}

    for m in raw_modules:
        m_order = m["order_index"]
        m_completed = m_order in completed_module_orders
        if is_admin_preview:
            is_unlocked = True
        else:
            is_unlocked = (m_order == 1) or ((m_order - 1) in completed_module_orders) or bool(m.get("is_unlocked"))
        m["completed"] = m_completed
        m["is_unlocked"] = is_unlocked
        course_modules.append(m)

    conn.close()

    video_dict = dict(video) if video else None
    if video_dict and not video_dict.get("embed_url"):
        v_id = get_youtube_video_id(video_dict.get("video_url") or video_dict.get("video_id"))
        if v_id:
            video_dict["embed_url"] = f"https://www.youtube-nocookie.com/embed/{v_id}?rel=0&playsinline=1"

    return jsonify({
        "course": course_dict,
        "module": module_dict,
        "video": video_dict,
        "content_items": content_items,
        "questions": questions,
        "course_modules": course_modules,
        "preview_mode": is_admin_preview
    })

@app.route("/api/modules/<int:module_id>/content-items/<int:item_id>/progress", methods=["POST"])
def update_student_content_item_progress(module_id, item_id):
    payload = decode_token(request)
    if not payload:
        return jsonify({"error": "Authentication required."}), 401

    user_id = payload["user_id"]
    user_role = payload.get("role")
    is_preview = request.args.get("preview", "false").lower() in ("true", "1") or request.headers.get("X-Admin-Preview") == "true"

    if user_role == "ADMIN" and is_preview:
        return jsonify({"message": "Preview mode: progress not recorded", "completed": True, "progress_pct": 100})

    data = request.json or {}
    progress_pct = max(0, min(100, int(data.get("progress_pct", 0))))
    last_position = float(data.get("last_position_seconds", 0.0))
    mark_completed = bool(data.get("completed", False))

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT item_type FROM module_content_items WHERE id = ? AND module_id = ?", (item_id, module_id))
    item_row = cursor.fetchone()
    if not item_row:
        conn.close()
        return jsonify({"error": "Content item not found in this module."}), 404

    item_type = item_row["item_type"]
    threshold_str = get_system_setting(conn, "video_watch_threshold_pct", "90")
    try:
        video_threshold = int(threshold_str)
    except Exception:
        video_threshold = 90

    if item_type == "VIDEO" and progress_pct >= video_threshold:
        mark_completed = True

    completed_val = 1 if mark_completed else 0

    cursor.execute("""
    INSERT INTO content_item_progress (user_id, content_item_id, module_id, completed, progress_pct, last_position_seconds, updated_at)
    VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
    ON CONFLICT(user_id, content_item_id) DO UPDATE SET
        completed = CASE WHEN excluded.completed = 1 THEN 1 ELSE content_item_progress.completed END,
        progress_pct = MAX(content_item_progress.progress_pct, excluded.progress_pct),
        last_position_seconds = excluded.last_position_seconds,
        updated_at = CURRENT_TIMESTAMP
    """, (user_id, item_id, module_id, completed_val, progress_pct, last_position))

    conn.commit()
    conn.close()

    return jsonify({
        "message": "Progress recorded",
        "completed": bool(completed_val),
        "progress_pct": progress_pct
    })

@app.route("/api/modules/<module_slug>/submit-assessment", methods=["POST"])
def submit_module_assessment(module_slug):
    payload = decode_token(request)
    if not payload:
        return jsonify({"error": "Authentication required"}), 401
        
    user_id = payload["user_id"]
    user_role = payload.get("role")
    is_preview = request.args.get("preview", "false").lower() in ("true", "1") or request.headers.get("X-Admin-Preview") == "true"
    is_admin_preview = is_preview and (user_role == "ADMIN")

    data = request.json or {}
    submitted_answers = data.get("answers", {})

    conn = get_db_connection()
    cursor = conn.cursor()

    order_val = int(module_slug) if module_slug.isdigit() else -1
    cursor.execute("SELECT id, course_id, title, order_index, passing_score FROM modules WHERE slug = ? OR order_index = ?", (module_slug, order_val))
    m_row = cursor.fetchone()
    if not m_row:
        conn.close()
        return jsonify({"error": "Module not found"}), 404

    module_id = m_row["id"]
    course_id = m_row["course_id"]
    module_title = m_row["title"]
    module_order = m_row["order_index"]
    
    # Passing score logic (from module setting or system setting default)
    sys_pass_str = get_system_setting(conn, "default_passing_score", "70")
    try:
        sys_pass_val = int(sys_pass_str)
    except Exception:
        sys_pass_val = 70
    passing_threshold = m_row["passing_score"] if m_row["passing_score"] is not None else sys_pass_val

    # Load canonical assessment questions from DB
    cursor.execute("SELECT questions_json FROM assessments WHERE module_id = ?", (module_id,))
    ass_row = cursor.fetchone()
    raw_questions = json.loads(ass_row["questions_json"]) if ass_row and ass_row["questions_json"] else []

    # Calculate score based on canonical answers
    total_questions = len(raw_questions)
    correct_count = 0
    question_results = []

    for idx, q in enumerate(raw_questions):
        user_ans = None
        q_id_str = str(q.get("id", idx + 1))
        idx_str = str(idx)

        if isinstance(submitted_answers, dict):
            user_ans = submitted_answers.get(q_id_str) or submitted_answers.get(idx_str) or submitted_answers.get(idx)
        elif isinstance(submitted_answers, list) and idx < len(submitted_answers):
            user_ans = submitted_answers[idx]

        correct_ans = q.get("answer")
        is_correct = (user_ans is not None) and (str(user_ans).strip().lower() == str(correct_ans).strip().lower())

        if is_correct:
            correct_count += 1

        question_results.append({
            "id": q.get("id", idx + 1),
            "question": q.get("question"),
            "user_answer": user_ans,
            "correct_answer": correct_ans,
            "is_correct": is_correct,
            "explanation": q.get("explanation", "")
        })

    score = int(round((correct_count / total_questions * 100))) if total_questions > 0 else 100
    passed = (score >= passing_threshold)
    completed_val = 1 if passed else 0

    if is_admin_preview:
        # Rule 9: In Admin Preview Mode, ZERO writes occur
        conn.close()
        return jsonify({
            "message": f"[PREVIEW MODE] Score: {score}% ({correct_count}/{total_questions} correct). No progress or credits recorded.",
            "score": score,
            "score_pct": score,
            "passed": passed,
            "correct_count": correct_count,
            "total_questions": total_questions,
            "results": question_results,
            "project_unlocked": None,
            "credits_awarded": 0,
            "total_credits": 0,
            "preview_mode": True
        })

    # Insert / Update learning progress
    cursor.execute("""
    INSERT INTO learning_progress (user_id, course_id, module_id, completed, score, updated_at)
    VALUES (?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
    ON CONFLICT(user_id, module_id) DO UPDATE SET 
        completed = CASE WHEN excluded.completed = 1 THEN 1 ELSE learning_progress.completed END,
        score = MAX(learning_progress.score, excluded.score),
        updated_at = CURRENT_TIMESTAMP
    """, (user_id, course_id, module_id, completed_val, score))

    # Update course progress on enrollment
    cursor.execute("SELECT COUNT(*) as total FROM modules WHERE course_id = ?", (course_id,))
    total_m = cursor.fetchone()["total"] or 1
    
    cursor.execute("SELECT COUNT(*) as comp FROM learning_progress WHERE user_id = ? AND course_id = ? AND completed = 1", (user_id, course_id))
    comp_m = cursor.fetchone()["comp"] or 0
    prog_pct = min(100, int((comp_m / total_m) * 100))

    cursor.execute("""
    UPDATE enrollments SET progress_pct = ?, last_accessed_at = CURRENT_TIMESTAMP 
    WHERE user_id = ? AND course_id = ?
    """, (prog_pct, user_id, course_id))

    if prog_pct == 100:
        cursor.execute("UPDATE enrollments SET completed_at = CURRENT_TIMESTAMP, status = 'COMPLETED' WHERE user_id = ? AND course_id = ? AND completed_at IS NULL", (user_id, course_id))

    # Unlock next module in course if passed
    if passed:
        cursor.execute("UPDATE modules SET is_unlocked = 1 WHERE course_id = ? AND order_index = ?", (course_id, module_order + 1))

    # Handle Learning Debt calculation
    concept_name = f"Concept: {module_title}"
    if passed:
        cursor.execute("""
        INSERT INTO learning_debt (user_id, course_id, concept_name, mastery_pct, learning_debt_pct, reason, status)
        VALUES (?, ?, ?, ?, 0, 'Mastery achieved through assessment completion.', 'Mastered')
        ON CONFLICT(user_id, course_id, concept_name) DO UPDATE SET
            mastery_pct = excluded.mastery_pct,
            learning_debt_pct = 0,
            status = 'Mastered',
            updated_at = CURRENT_TIMESTAMP
        """, (user_id, course_id, concept_name, score))
    else:
        debt_val = 100 - score
        cursor.execute("""
        INSERT INTO learning_debt (user_id, course_id, concept_name, mastery_pct, learning_debt_pct, reason, status)
        VALUES (?, ?, ?, ?, ?, 'Concept deficit detected in module assessment.', 'Unresolved')
        ON CONFLICT(user_id, course_id, concept_name) DO UPDATE SET
            mastery_pct = excluded.mastery_pct,
            learning_debt_pct = excluded.learning_debt_pct,
            status = 'Unresolved',
            updated_at = CURRENT_TIMESTAMP
        """, (user_id, course_id, concept_name, score, debt_val))

    # Check if completing this module unlocks a project
    project_unlocked_info = None
    if passed:
        cursor.execute("""
        SELECT id, project_number, title FROM projects
        WHERE course_id = ? AND (prereq_module_index_1 = ? OR prereq_module_index_2 = ?)
        """, (course_id, module_order, module_order))
        p_check = cursor.fetchone()

        if p_check:
            p_id = p_check["id"]
            cursor.execute("""
            SELECT m.order_index, lp.completed
            FROM modules m
            JOIN projects p ON p.id = ?
            LEFT JOIN learning_progress lp ON m.id = lp.module_id AND lp.user_id = ?
            WHERE m.course_id = ? AND m.order_index IN (p.prereq_module_index_1, p.prereq_module_index_2)
            """, (p_id, user_id, course_id))
            comp_rows = cursor.fetchall()
            if len(comp_rows) >= 2 and all(r["completed"] == 1 for r in comp_rows):
                project_unlocked_info = {
                    "id": p_check["id"],
                    "project_number": p_check["project_number"],
                    "title": p_check["title"]
                }

    # Award credits ONLY IF passed (Rule 4: dynamic reward from system_settings, issued once per user/module, retakes 0)
    awarded_credits = 0
    total_credits = 0
    if passed:
        awarded_credits, total_credits = award_module_completion_credits(conn, user_id, module_id, course_id, module_title)
    else:
        cursor.execute("SELECT credit_balance FROM users WHERE id = ?", (user_id,))
        u_bal = cursor.fetchone()
        total_credits = u_bal["credit_balance"] if u_bal and u_bal["credit_balance"] is not None else 0

    log_activity(conn, user_id, "SUBMIT_ASSESSMENT", f"Submitted {module_title} assessment with score {score}% (Passed: {passed}, +{awarded_credits} credits)")
    conn.commit()
    conn.close()

    if passed:
        msg = f"Congratulations! You passed with a score of {score}% ({correct_count}/{total_questions} correct). +{awarded_credits} credits awarded!"
    else:
        msg = f"Score: {score}% ({correct_count}/{total_questions} correct). You need at least {passing_threshold}% to pass this module. Please review the lesson content and try again."

    return jsonify({
        "message": msg,
        "score": score,
        "score_pct": score,
        "passed": passed,
        "correct_count": correct_count,
        "total_questions": total_questions,
        "results": question_results,
        "project_unlocked": project_unlocked_info,
        "credits_awarded": awarded_credits,
        "total_credits": total_credits
    })

@app.route("/api/student/courses/<course_slug>/certificate", methods=["GET"])
def get_student_course_certificate(course_slug):
    payload = decode_token(request)
    if not payload:
        return jsonify({"error": "Authentication required."}), 401

    user_id = payload["user_id"]
    user_role = payload.get("role")
    is_preview = request.args.get("preview", "false").lower() in ("true", "1") or request.headers.get("X-Admin-Preview") == "true"
    is_admin_preview = is_preview and (user_role == "ADMIN")

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM courses WHERE slug = ?", (course_slug,))
    course = cursor.fetchone()
    if not course:
        conn.close()
        return jsonify({"error": "Course not found"}), 404
    
    course_dict = dict(course)
    course_id = course_dict["id"]

    cursor.execute("SELECT * FROM users WHERE id = ?", (user_id,))
    user_row = cursor.fetchone()
    user_dict = dict(user_row) if user_row else {"name": "Student"}

    cursor.execute("SELECT COUNT(*) as total FROM modules WHERE course_id = ?", (course_id,))
    total_mods = cursor.fetchone()["total"] or 1

    cursor.execute("""
    SELECT COUNT(*) as completed_count 
    FROM learning_progress 
    WHERE user_id = ? AND course_id = ? AND completed = 1
    """, (user_id, course_id))
    completed_mods = cursor.fetchone()["completed_count"] or 0

    is_complete = (completed_mods >= total_mods) or is_admin_preview
    if not is_complete:
        conn.close()
        return jsonify({
            "eligible": False,
            "message": f"Course not yet completed ({completed_mods}/{total_mods} modules finished). Complete all modules to earn your certificate.",
            "completed_modules": completed_mods,
            "total_modules": total_mods
        }), 400

    cert_hash = hashlib.sha256(f"CERT-{course_id}-{user_id}-{course_dict['title']}".encode()).hexdigest()[:10].upper()
    cert_id = f"DED-{course_id:03d}-{user_id:04d}-{cert_hash}"

    cursor.execute("SELECT completed_at, enrolled_at FROM enrollments WHERE user_id = ? AND course_id = ?", (user_id, course_id))
    enr_row = cursor.fetchone()
    comp_date = enr_row["completed_at"] if enr_row and enr_row["completed_at"] else (enr_row["enrolled_at"] if enr_row else datetime.datetime.now().strftime("%Y-%m-%d"))
    conn.close()

    return jsonify({
        "eligible": True,
        "certificate_id": cert_id,
        "student_name": user_dict.get("name", "Student"),
        "course_title": course_dict.get("title"),
        "course_slug": course_dict.get("slug"),
        "instructor_name": course_dict.get("instructor_name", "DEDCODE Faculty"),
        "category": course_dict.get("category"),
        "completion_date": str(comp_date)[:10],
        "verified": True,
        "skills_covered": json.loads(course_dict.get("skills_covered_json") or "[]")
    })

@app.route("/api/rag/ask-module", methods=["POST"])
def ask_rag_tutor():
    data = request.json or {}
    question = data.get("question", "").strip()
    module_slug_or_id = data.get("module_slug") or data.get("module_id") or "m01"
    language = data.get("language", "English")

    if not question:
        return jsonify({"error": "Question required"}), 400

    conn = get_db_connection()
    cursor = conn.cursor()
    order_val = int(str(module_slug_or_id)) if str(module_slug_or_id).isdigit() else -1
    cursor.execute("""
    SELECT m.id, m.title, c.title as course_title, v.professor, v.institution, v.transcript 
    FROM modules m 
    JOIN courses c ON m.course_id = c.id
    LEFT JOIN videos v ON m.id = v.module_id 
    WHERE m.slug = ? OR m.id = ? OR m.order_index = ?
    """, (str(module_slug_or_id), str(module_slug_or_id), order_val))
    row = cursor.fetchone()
    conn.close()

    module_title = row["title"] if row else "Machine Learning Module"
    course_title = row["course_title"] if row else "Applied Machine Learning"
    professor = row["professor"] if row and row["professor"] else "IIT Madras Faculty"
    institution = row["institution"] if row and row["institution"] else "IIT Madras / NPTEL"
    transcript = row["transcript"] if row and row["transcript"] else "Core video lecture transcript explaining data preparation and vector math."

    response = rag_tutor.answer_module_question(
        question=question,
        module_title=module_title,
        professor=professor,
        institution=institution,
        transcript=transcript,
        language=language
    )

    return jsonify(response)

@app.route("/api/projects/visual-flow", methods=["POST"])
def code_visual_flow():
    data = request.json or {}
    code = data.get("code", "")
    flow = code_visualizer.generate_visual_flow(code)
    return jsonify(flow)

@app.route("/api/projects/submit", methods=["POST"])
def submit_project():
    payload = verify_student(request)
    user_id = payload["user_id"] if payload else 1
    data = request.json or {}
    project_id = data.get("project_id", 1)
    code = data.get("code", "")

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT title FROM projects WHERE id = ?", (project_id,))
    p_row = cursor.fetchone()
    p_title = p_row["title"] if p_row else "Mini Project"

    evaluation = project_mentor.evaluate_submission(p_title, code)
    score = evaluation["score"]
    status = "Completed" if evaluation["passed"] else "In Progress"

    cursor.execute("""
    INSERT INTO project_progress (user_id, project_id, status, code, score, ai_feedback, updated_at)
    VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
    ON CONFLICT(user_id, project_id) DO UPDATE SET
        status = excluded.status,
        code = excluded.code,
        score = excluded.score,
        ai_feedback = excluded.ai_feedback,
        updated_at = CURRENT_TIMESTAMP
    """, (user_id, project_id, status, code, score, evaluation["feedback"]))

    log_activity(conn, user_id, "SUBMIT_PROJECT", f"Submitted {p_title} (Score: {score})")
    conn.commit()
    conn.close()

    return jsonify(evaluation)

# ================= ADMIN CONSOLE & GOVERNANCE =================

@app.route("/api/admin/stats", methods=["GET"])
def admin_stats():
    payload = verify_admin(request)
    if not payload:
        return jsonify({"error": "Access Denied"}), 403

    stats = get_dashboard_stats()
    return jsonify(stats)

@app.route("/api/admin/students", methods=["GET"])
def admin_students_list():
    payload = verify_admin(request)
    if not payload:
        return jsonify({"error": "Access Denied"}), 403

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT DISTINCT id FROM users WHERE role = 'STUDENT' ORDER BY id DESC")
    student_rows = cursor.fetchall()
    conn.close()

    students = []
    seen_ids = set()
    for r in student_rows:
        s_id = r["id"]
        if s_id in seen_ids:
            continue
        seen_ids.add(s_id)
        an = get_student_analytics(s_id)
        if an:
            students.append({
                "id": an["student"]["id"],
                "name": an["student"]["name"],
                "email": an["student"]["email"],
                "subscription_plan": an["subscription"]["plan_name"],
                "subscription_status": an["subscription"]["status"],
                "enrolled_count": len(an["enrolled_courses"]),
                "enrolled_courses": [c["title"] for c in an["enrolled_courses"]],
                "avg_progress": an["overall_progress_pct"],
                "learning_debt": an["learning_debt_display"],
                "concepts_mastered": an["concepts_mastered"],
                "last_activity": an["last_activity"],
                "status": an["status"]
            })

    return jsonify({"students": students})

@app.route("/api/admin/students/<int:student_id>", methods=["GET"])
def admin_student_detail(student_id):
    payload = verify_admin(request)
    if not payload:
        return jsonify({"error": "Access Denied"}), 403

    analytics = get_student_analytics(student_id)
    if not analytics:
        return jsonify({"error": "Student not found"}), 404

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
    SELECT lp.*, m.title as module_title, c.title as course_title
    FROM learning_progress lp
    JOIN modules m ON lp.module_id = m.id
    JOIN courses c ON lp.course_id = c.id
    WHERE lp.user_id = ?
    ORDER BY lp.updated_at DESC
    """, (student_id,))
    module_progress = [dict(r) for r in cursor.fetchall()]

    cursor.execute("""
    SELECT ld.*, c.title as course_title
    FROM learning_debt ld
    JOIN courses c ON ld.course_id = c.id
    WHERE ld.user_id = ?
    """, (student_id,))
    learning_debt_items = [dict(r) for r in cursor.fetchall()]

    cursor.execute("""
    SELECT pp.*, p.title as project_title, c.title as course_title
    FROM project_progress pp
    JOIN projects p ON pp.project_id = p.id
    JOIN courses c ON p.course_id = c.id
    WHERE pp.user_id = ?
    """, (student_id,))
    project_progress = [dict(r) for r in cursor.fetchall()]

    cursor.execute("""
    SELECT cm.*, m.title as module_title
    FROM chat_messages cm
    JOIN modules m ON cm.module_id = m.id
    WHERE cm.user_id = ?
    ORDER BY cm.timestamp DESC
    """, (student_id,))
    chat_history = [dict(r) for r in cursor.fetchall()]

    cursor.execute("""
    SELECT * FROM activity_logs WHERE user_id = ? ORDER BY timestamp DESC
    """, (student_id,))
    activity_logs = [dict(r) for r in cursor.fetchall()]

    conn.close()

    return jsonify({
        "analytics": analytics,
        "module_progress": module_progress,
        "learning_debt_items": learning_debt_items,
        "project_progress": project_progress,
        "chat_history": chat_history,
        "activity_logs": activity_logs
    })

@app.route("/api/admin/enrollments", methods=["GET"])
def admin_enrollments_list():
    payload = verify_admin(request)
    if not payload:
        return jsonify({"error": "Access Denied"}), 403

    enrollments = get_enrollment_analytics()
    return jsonify({"enrollments": enrollments})

@app.route("/api/admin/video/validate", methods=["POST"])
def validate_video():
    url_or_id = request.json.get("url", "") if request.json else ""
    v_id = get_youtube_video_id(url_or_id)
    if not v_id:
        return jsonify({"valid": False, "error": "Invalid YouTube URL or Video ID."}), 400
    return jsonify({
        "valid": True,
        "videoId": v_id,
        "watchUrl": f"https://www.youtube.com/watch?v={v_id}",
        "embedUrl": f"https://www.youtube-nocookie.com/embed/{v_id}?rel=0&playsinline=1"
    })

@app.route("/api/admin/video/save", methods=["POST"])
def save_admin_video():
    payload = verify_admin(request)
    if not payload:
        return jsonify({"error": "Access Denied"}), 403

    admin_id = payload["user_id"]
    data = request.json or {}
    module_id = data.get("module_id")
    youtube_url = data.get("youtube_url", "").strip()
    professor = data.get("professor", "Faculty").strip()
    institution = data.get("institution", "Educational Institution").strip()
    source = data.get("source", "NPTEL / Official Channel").strip()
    duration = data.get("duration", "25:00").strip()
    transcript = data.get("transcript", "").strip()

    if not module_id:
        return jsonify({"error": "Module ID is required"}), 400

    video_id = get_youtube_video_id(youtube_url)
    if not video_id:
        return jsonify({"error": "Video cannot be embedded. Please enter a valid YouTube URL or Video ID."}), 400

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT id, title, course_id FROM modules WHERE id = ?", (module_id,))
    module_row = cursor.fetchone()
    if not module_row:
        conn.close()
        return jsonify({"error": "Module not found"}), 404

    mod_title = module_row["title"]
    title = data.get("title", mod_title).strip() or mod_title

    video_url = f"https://www.youtube.com/watch?v={video_id}"
    embed_url = f"https://www.youtube-nocookie.com/embed/{video_id}?rel=0&playsinline=1"

    cursor.execute("""
    INSERT INTO videos (module_id, title, provider, video_id, video_url, embed_url, professor, institution, source, duration, transcript, is_embeddable)
    VALUES (?, ?, 'youtube', ?, ?, ?, ?, ?, ?, ?, ?, 1)
    ON CONFLICT(module_id) DO UPDATE SET
        title = excluded.title,
        video_id = excluded.video_id,
        video_url = excluded.video_url,
        embed_url = excluded.embed_url,
        professor = excluded.professor,
        institution = excluded.institution,
        source = excluded.source,
        duration = excluded.duration,
        transcript = excluded.transcript,
        is_embeddable = 1
    """, (module_id, title, video_id, video_url, embed_url, professor, institution, source, duration, transcript))

    log_activity(conn, admin_id, "SAVE_VIDEO", f"Updated video for {mod_title} (ID: {video_id})")
    conn.commit()

    cursor.execute("SELECT * FROM videos WHERE module_id = ?", (module_id,))
    saved_video = dict(cursor.fetchone())
    conn.close()

    return jsonify({
        "message": f"Video successfully assigned to {mod_title}!",
        "video": saved_video
    })

@app.route("/api/admin/courses/modules", methods=["GET"])
def admin_courses_modules():
    payload = verify_admin(request)
    if not payload:
        return jsonify({"error": "Access Denied"}), 403

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT id, slug, title FROM courses ORDER BY id ASC")
    courses = [dict(c) for c in cursor.fetchall()]

    for c in courses:
        cursor.execute("""
        SELECT m.id, m.slug, m.title, m.order_index, v.video_id, v.embed_url, v.professor, v.institution, v.duration, v.source, v.transcript
        FROM modules m
        LEFT JOIN videos v ON m.id = v.module_id
        WHERE m.course_id = ?
        ORDER BY m.order_index ASC
        """, (c["id"],))
        c["modules"] = [dict(m) for m in cursor.fetchall()]

    conn.close()
    return jsonify({"courses": courses})

# ================= MENTOR-LED PERSONALIZED LEARNING REST APIS =================

# 1. Public Mentors Directory
@app.route("/api/public/mentors", methods=["GET"])
def public_mentors_directory():
    conn = get_db_connection()
    mentors = list_mentors(conn, active_only=True)
    conn.close()
    return jsonify({"mentors": mentors})

# 2. Student Learning Profile & Auto Allocation (Phase 1)
@app.route("/api/student/learning-profile", methods=["GET"])
def student_get_learning_profile():
    payload = verify_student(request)
    if not payload:
        return jsonify({"error": "Student authentication required."}), 401

    user_id = payload["user_id"]
    conn = get_db_connection()
    profile = get_student_learning_profile(conn, user_id)
    active_mentor = get_active_mentor_for_student(conn, user_id)
    conn.close()

    return jsonify({
        "profile": profile,
        "active_mentor": active_mentor,
        "has_profile": profile is not None,
        "onboarding_completed": bool(profile and profile.get("onboarding_completed"))
    })

@app.route("/api/student/learning-profile", methods=["POST"])
def student_save_learning_profile_and_allocate():
    payload = verify_student(request)
    if not payload:
        return jsonify({"error": "Student authentication required."}), 401

    user_id = payload["user_id"]
    data = request.json or {}
    conn = get_db_connection()
    
    # Save student profile
    saved_profile = save_student_learning_profile(conn, user_id, data)
    
    # Auto-allocate mentor
    allocation_res = allocate_mentor_for_student(conn, user_id, assigned_by="AUTO")
    
    active_mentor = get_active_mentor_for_student(conn, user_id)
    log_activity(conn, user_id, "SAVE_LEARNING_PROFILE", f"Student saved learning profile. Mentor Allocation: {allocation_res.get('status')}")
    conn.commit()
    conn.close()

    return jsonify({
        "message": "Learning profile saved successfully!",
        "profile": saved_profile,
        "allocation": allocation_res,
        "active_mentor": active_mentor,
        "mentor": active_mentor
    })

# 3. Mentor Profile Management
@app.route("/api/mentor/profile", methods=["GET"])
def mentor_get_own_profile():
    payload = verify_mentor(request)
    if not payload:
        return jsonify({"error": "Mentor authorization required."}), 401

    user_id = payload["user_id"]
    conn = get_db_connection()
    profile = get_mentor_profile(conn, user_id)
    conn.close()

    if not profile:
        return jsonify({"error": "Mentor profile not found"}), 404

    return jsonify({"mentor": profile})

@app.route("/api/mentor/profile", methods=["PUT"])
def mentor_update_own_profile():
    payload = verify_mentor(request)
    if not payload:
        return jsonify({"error": "Mentor authorization required."}), 401

    user_id = payload["user_id"]
    data = request.json or {}
    conn = get_db_connection()
    cursor = conn.cursor()

    subjects = data.get("subjects") or []
    skill_levels = data.get("skill_levels") or ["BEGINNER", "INTERMEDIATE", "ADVANCED"]
    languages = data.get("languages") or ["English"]
    capacity = int(data.get("capacity", 10))
    bio = data.get("bio", "")
    specialization = data.get("specialization", "")

    cursor.execute("""
    INSERT INTO mentor_profiles (user_id, subjects_json, skill_levels_json, languages_json, capacity, bio, specialization, updated_at)
    VALUES (?, ?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
    ON CONFLICT(user_id) DO UPDATE SET
        subjects_json = excluded.subjects_json,
        skill_levels_json = excluded.skill_levels_json,
        languages_json = excluded.languages_json,
        capacity = excluded.capacity,
        bio = excluded.bio,
        specialization = excluded.specialization,
        updated_at = CURRENT_TIMESTAMP
    """, (
        user_id,
        json.dumps(subjects),
        json.dumps(skill_levels),
        json.dumps(languages),
        capacity,
        bio,
        specialization
    ))
    conn.commit()
    updated = get_mentor_profile(conn, user_id)
    conn.close()

    return jsonify({"message": "Mentor profile updated successfully!", "mentor": updated})

# 4. Mentor Assigned Students List & Student Detail (Strict Rule 2)
@app.route("/api/mentor/students", methods=["GET"])
def mentor_get_assigned_students():
    payload = verify_mentor(request)
    if not payload:
        return jsonify({"error": "Mentor authorization required."}), 401

    mentor_id = payload["user_id"]
    conn = get_db_connection()
    students = get_mentor_students_list(conn, mentor_id)
    conn.close()
    return jsonify({"students": students, "count": len(students)})

@app.route("/api/mentor/students/<int:student_id>", methods=["GET"])
def mentor_get_student_detail(student_id):
    payload = verify_mentor(request)
    if not payload:
        return jsonify({"error": "Mentor authorization required."}), 401

    mentor_id = payload["user_id"]
    conn = get_db_connection()

    # Rule 2: Mentor can only view assigned students with ACTIVE assignment
    if not verify_mentor_student_assignment(conn, mentor_id, student_id):
        conn.close()
        return jsonify({"error": "403 — Unauthorized. Student is not actively assigned to your mentorship."}), 403

    cursor = conn.cursor()
    cursor.execute("SELECT id, name, email, streak_days, last_login_at, created_at FROM users WHERE id = ?", (student_id,))
    s_user = cursor.fetchone()
    if not s_user:
        conn.close()
        return jsonify({"error": "Student not found"}), 404

    profile = get_student_learning_profile(conn, student_id)
    
    # Fetch assigned mentor courses & lesson progress for this student
    cursor.execute("""
    SELECT c.id as course_id, c.title as course_title, c.subject, c.status as course_status,
           m.id as module_id, m.title as module_title,
           l.id as lesson_id, l.title as lesson_title, l.topic,
           lp.completed, lp.watch_pct, lp.time_spent_seconds, lp.quiz_score, lp.updated_at as progress_updated_at
    FROM mentor_course_assignments mca
    JOIN mentor_courses c ON mca.course_id = c.id
    LEFT JOIN mentor_modules m ON m.course_id = c.id
    LEFT JOIN mentor_lessons l ON l.module_id = m.id
    LEFT JOIN mentor_lesson_progress lp ON lp.lesson_id = l.id AND lp.user_id = ?
    WHERE mca.student_id = ? AND c.mentor_id = ?
    ORDER BY c.id, m.order_index, l.order_index
    """, (student_id, student_id, mentor_id))
    curriculum_progress = [dict(r) for r in cursor.fetchall()]

    # Fetch recommendations
    cursor.execute("""
    SELECT * FROM mentor_recommendations 
    WHERE user_id = ? AND mentor_id = ? 
    ORDER BY created_at DESC
    """, (student_id, mentor_id))
    recommendations = [dict(r) for r in cursor.fetchall()]

    # Fetch recent behavior events
    cursor.execute("""
    SELECT * FROM behavior_events 
    WHERE user_id = ? 
    ORDER BY timestamp DESC LIMIT 30
    """, (student_id,))
    recent_events = [dict(r) for r in cursor.fetchall()]

    conn.close()

    return jsonify({
        "student": dict(s_user),
        "profile": profile,
        "curriculum_progress": curriculum_progress,
        "recommendations": recommendations,
        "recent_behavior_events": recent_events
    })

# 5. Admin Mentor Management & Reassignments
@app.route("/api/admin/mentors", methods=["GET"])
def admin_get_all_mentors():
    payload = verify_admin(request)
    if not payload:
        return jsonify({"error": "Administrator authorization required."}), 401

    conn = get_db_connection()
    mentors = list_mentors(conn, active_only=False)
    conn.close()
    return jsonify({"mentors": mentors})

@app.route("/api/admin/mentor-assignments", methods=["GET"])
def admin_get_mentor_assignments():
    payload = verify_admin(request)
    if not payload:
        return jsonify({"error": "Administrator authorization required."}), 401

    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
    SELECT ma.*,
           u_s.name as student_name, u_s.email as student_email,
           u_m.name as mentor_name, u_m.email as mentor_email
    FROM mentor_assignments ma
    JOIN users u_s ON ma.student_id = u_s.id
    JOIN users u_m ON ma.mentor_id = u_m.id
    ORDER BY ma.assigned_at DESC
    """)
    assignments = []
    for r in cursor.fetchall():
        d = dict(r)
        d["match_reasons"] = json.loads(d.get("match_reasons_json") or "[]")
        assignments.append(d)
    conn.close()
    return jsonify({"assignments": assignments})

@app.route("/api/admin/mentor-unassigned", methods=["GET"])
def admin_get_unassigned_students():
    payload = verify_admin(request)
    if not payload:
        return jsonify({"error": "Administrator authorization required."}), 401

    conn = get_db_connection()
    unassigned = get_unassigned_students_list(conn)
    conn.close()
    return jsonify({"unassigned_students": unassigned, "count": len(unassigned)})

@app.route("/api/admin/mentor-assign", methods=["POST"])
def admin_assign_student_mentor():
    payload = verify_admin(request)
    if not payload:
        return jsonify({"error": "Administrator authorization required."}), 401

    admin_id = payload["user_id"]
    data = request.json or {}
    student_id = data.get("student_id")
    mentor_id = data.get("mentor_id")
    reason = data.get("reason", "Admin manual assignment")

    if not student_id or not mentor_id:
        return jsonify({"error": "student_id and mentor_id are required."}), 400

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT id, name FROM users WHERE id = ? AND role = 'STUDENT'", (student_id,))
    s_user = cursor.fetchone()
    if not s_user:
        conn.close()
        return jsonify({"error": "Student not found"}), 404

    cursor.execute("SELECT id, name FROM users WHERE id = ? AND role = 'MENTOR'", (mentor_id,))
    m_user = cursor.fetchone()
    if not m_user:
        conn.close()
        return jsonify({"error": "Mentor not found"}), 404

    # Allocate / Reassign with ADMIN flag
    res = allocate_mentor_for_student(conn, student_id, preferred_mentor_id=mentor_id, assigned_by="ADMIN")
    
    log_activity(conn, admin_id, "ADMIN_REASSIGN_MENTOR", f"Admin assigned Student #{student_id} ({s_user['name']}) to Mentor #{mentor_id} ({m_user['name']}). Reason: {reason}")
    conn.commit()
    conn.close()

    return jsonify({
        "message": f"Successfully assigned {s_user['name']} to mentor {m_user['name']}!",
        "result": res
    })

# 6. Mentor Course Authoring (Phase 2)
@app.route("/api/mentor/courses", methods=["GET"])
def mentor_get_courses():
    payload = verify_mentor_or_admin(request)
    if not payload:
        return jsonify({"error": "Authorization required."}), 401

    mentor_id = payload["user_id"]
    conn = get_db_connection()
    cursor = conn.cursor()

    if payload.get("role") == "ADMIN":
        cursor.execute("""
        SELECT mc.*, u.name as mentor_name, u.email as mentor_email
        FROM mentor_courses mc
        JOIN users u ON mc.mentor_id = u.id
        ORDER BY mc.updated_at DESC
        """)
    else:
        cursor.execute("SELECT * FROM mentor_courses WHERE mentor_id = ? ORDER BY updated_at DESC", (mentor_id,))
    
    courses = [dict(c) for c in cursor.fetchall()]
    for c in courses:
        c_id = c["id"]
        cursor.execute("SELECT COUNT(*) as cnt FROM mentor_modules WHERE course_id = ?", (c_id,))
        c["module_count"] = cursor.fetchone()["cnt"] or 0
        
        cursor.execute("SELECT COUNT(*) as cnt FROM mentor_course_assignments WHERE course_id = ?", (c_id,))
        c["assigned_student_count"] = cursor.fetchone()["cnt"] or 0

    conn.close()
    return jsonify({"courses": courses})

@app.route("/api/mentor/courses", methods=["POST"])
def mentor_create_course():
    payload = verify_mentor(request)
    if not payload:
        return jsonify({"error": "Mentor authorization required."}), 401

    mentor_id = payload["user_id"]
    data = request.json or {}
    title = (data.get("title") or "").strip()
    subject = (data.get("subject") or "Machine Learning").strip()
    description = (data.get("description") or "").strip()
    slug = (data.get("slug") or re.sub(r'[^a-zA-Z0-9]+', '-', title.lower()).strip('-')).strip()

    if not title:
        return jsonify({"error": "Course title is required."}), 400

    conn = get_db_connection()
    cursor = conn.cursor()
    
    # Ensure unique slug
    base_slug = slug or "mentor-course"
    counter = 1
    while True:
        cursor.execute("SELECT id FROM mentor_courses WHERE slug = ?", (slug,))
        if not cursor.fetchone():
            break
        slug = f"{base_slug}-{counter}"
        counter += 1

    cursor.execute("""
    INSERT INTO mentor_courses (mentor_id, title, slug, description, subject, status)
    VALUES (?, ?, ?, ?, ?, 'DRAFT')
    """, (mentor_id, title, slug, description, subject))
    course_id = cursor.lastrowid

    # Optional initial student assignment
    assigned_students = data.get("assigned_student_ids") or []
    for s_id in assigned_students:
        if verify_mentor_student_assignment(conn, mentor_id, int(s_id)):
            cursor.execute("INSERT OR IGNORE INTO mentor_course_assignments (course_id, student_id) VALUES (?, ?)", (course_id, int(s_id)))

    log_activity(conn, mentor_id, "CREATE_MENTOR_COURSE", f"Mentor created draft course: {title}")
    conn.commit()
    conn.close()

    return jsonify({
        "message": "Mentor course created in DRAFT status!",
        "course": {
            "id": course_id,
            "title": title,
            "slug": slug,
            "subject": subject,
            "description": description,
            "status": "DRAFT"
        }
    }), 201

@app.route("/api/mentor/courses/<int:course_id>", methods=["GET"])
def mentor_get_course_detail(course_id):
    payload = verify_mentor_or_admin(request)
    if not payload:
        return jsonify({"error": "Authorization required."}), 401

    mentor_id = payload["user_id"]
    role = payload.get("role")
    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM mentor_courses WHERE id = ?", (course_id,))
    c_row = cursor.fetchone()
    if not c_row:
        conn.close()
        return jsonify({"error": "Course not found"}), 404

    c_dict = dict(c_row)
    if role != "ADMIN" and c_dict["mentor_id"] != mentor_id:
        conn.close()
        return jsonify({"error": "403 — Unauthorized access to course."}), 403

    # Load modules & lessons
    cursor.execute("SELECT * FROM mentor_modules WHERE course_id = ? ORDER BY order_index ASC", (course_id,))
    modules = [dict(m) for m in cursor.fetchall()]

    for m in modules:
        m_id = m["id"]
        cursor.execute("SELECT * FROM mentor_lessons WHERE module_id = ? ORDER BY order_index ASC", (m_id,))
        raw_lessons = [dict(l) for l in cursor.fetchall()]
        
        for l in raw_lessons:
            l["code_examples"] = json.loads(l.get("code_examples_json") or "[]")
            l["practice_exercises"] = json.loads(l.get("practice_exercises_json") or "[]")
            l["downloadable_materials"] = json.loads(l.get("downloadable_materials_json") or "[]")
            l["quiz_questions"] = json.loads(l.get("quiz_questions_json") or "[]")
            
            # Fetch attached video if any
            cursor.execute("SELECT id, title, filename, file_size_bytes, mime_type, duration_seconds, processing_status FROM mentor_videos WHERE lesson_id = ?", (l["id"],))
            v_row = cursor.fetchone()
            l["video"] = dict(v_row) if v_row else None

        m["lessons"] = raw_lessons

    # Load assigned students
    cursor.execute("""
    SELECT u.id, u.name, u.email 
    FROM mentor_course_assignments mca
    JOIN users u ON mca.student_id = u.id
    WHERE mca.course_id = ?
    """, (course_id,))
    assigned_students = [dict(s) for s in cursor.fetchall()]

    conn.close()

    return jsonify({
        "course": c_dict,
        "modules": modules,
        "assigned_students": assigned_students
    })

@app.route("/api/mentor/courses/<int:course_id>/publish", methods=["POST"])
def mentor_publish_and_assign_course(course_id):
    payload = verify_mentor_or_admin(request)
    if not payload:
        return jsonify({"error": "Authorization required."}), 401

    mentor_id = payload["user_id"]
    role = payload.get("role")
    data = request.json or {}
    target_student_ids = data.get("student_ids") or []
    status = data.get("status", "PUBLISHED")

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM mentor_courses WHERE id = ?", (course_id,))
    c_row = cursor.fetchone()
    if not c_row:
        conn.close()
        return jsonify({"error": "Course not found"}), 404

    c_dict = dict(c_row)
    if role != "ADMIN" and c_dict["mentor_id"] != mentor_id:
        conn.close()
        return jsonify({"error": "403 — Unauthorized access to course."}), 403

    # Check that any assigned videos have status == 'ready' (Rule 4)
    cursor.execute("""
    SELECT mv.id, mv.processing_status, ml.title as lesson_title
    FROM mentor_videos mv
    JOIN mentor_lessons ml ON mv.lesson_id = ml.id
    JOIN mentor_modules mm ON ml.module_id = mm.id
    WHERE mm.course_id = ? AND mv.processing_status != 'ready'
    """, (course_id,))
    unready_videos = cursor.fetchall()
    if unready_videos and status == "PUBLISHED":
        conn.close()
        unready_titles = ", ".join([r["lesson_title"] for r in unready_videos])
        return jsonify({"error": f"Cannot publish course: Videos in '{unready_titles}' are still processing or not ready."}), 400

    cursor.execute("UPDATE mentor_courses SET status = ?, updated_at = CURRENT_TIMESTAMP WHERE id = ?", (status, course_id))

    # Assign to verified students
    assigned_count = 0
    for s_id in target_student_ids:
        s_id = int(s_id)
        if role == "ADMIN" or verify_mentor_student_assignment(conn, mentor_id, s_id):
            cursor.execute("INSERT OR IGNORE INTO mentor_course_assignments (course_id, student_id) VALUES (?, ?)", (course_id, s_id))
            assigned_count += 1

    log_activity(conn, mentor_id, "PUBLISH_MENTOR_COURSE", f"Mentor set course #{course_id} status to {status} and assigned to {assigned_count} students")
    conn.commit()
    conn.close()

    return jsonify({
        "message": f"Course status updated to {status} and assigned to {assigned_count} students!",
        "status": status,
        "assigned_count": assigned_count
    })

# 7. Mentor Module & Lesson Builder (Phase 2 & 3)
@app.route("/api/mentor/courses/<int:course_id>/modules", methods=["POST"])
def mentor_create_module(course_id):
    payload = verify_mentor_or_admin(request)
    if not payload:
        return jsonify({"error": "Authorization required."}), 401

    mentor_id = payload["user_id"]
    data = request.json or {}
    title = (data.get("title") or "").strip()
    description = (data.get("description") or "").strip()
    order_index = int(data.get("order_index", 1))

    if not title:
        return jsonify({"error": "Module title is required."}), 400

    conn = get_db_connection()
    cursor = conn.cursor()

    slug = re.sub(r'[^a-zA-Z0-9]+', '-', title.lower()).strip('-') or f"m-{order_index}"
    cursor.execute("""
    INSERT INTO mentor_modules (course_id, title, slug, description, order_index)
    VALUES (?, ?, ?, ?, ?)
    """, (course_id, title, slug, description, order_index))
    module_id = cursor.lastrowid
    conn.commit()
    conn.close()

    return jsonify({"message": "Module created successfully!", "module_id": module_id}), 201

@app.route("/api/mentor/modules/<int:module_id>/lessons", methods=["POST"])
def mentor_create_lesson(module_id):
    payload = verify_mentor_or_admin(request)
    if not payload:
        return jsonify({"error": "Authorization required."}), 401

    data = request.json or {}
    title = (data.get("title") or "").strip()
    topic = (data.get("topic") or title).strip()
    notes_md = data.get("notes_md", "")
    code_examples = data.get("code_examples", [])
    practice_exercises = data.get("practice_exercises", [])
    downloadable_materials = data.get("downloadable_materials", [])
    quiz_questions = data.get("quiz_questions", [])
    order_index = int(data.get("order_index", 1))
    status = data.get("status", "PUBLISHED")

    if not title:
        return jsonify({"error": "Lesson title is required."}), 400

    conn = get_db_connection()
    cursor = conn.cursor()

    slug = re.sub(r'[^a-zA-Z0-9]+', '-', title.lower()).strip('-') or f"l-{order_index}"
    cursor.execute("""
    INSERT INTO mentor_lessons (
        module_id, title, slug, topic, notes_md, code_examples_json,
        practice_exercises_json, downloadable_materials_json, quiz_questions_json,
        order_index, status
    )
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, (
        module_id, title, slug, topic, notes_md,
        json.dumps(code_examples), json.dumps(practice_exercises),
        json.dumps(downloadable_materials), json.dumps(quiz_questions),
        order_index, status
    ))
    lesson_id = cursor.lastrowid
    conn.commit()
    conn.close()

    return jsonify({"message": "Lesson created successfully!", "lesson_id": lesson_id}), 201

@app.route("/api/mentor/lessons/<int:lesson_id>", methods=["PUT"])
def mentor_update_lesson(lesson_id):
    payload = verify_mentor_or_admin(request)
    if not payload:
        return jsonify({"error": "Authorization required."}), 401

    data = request.json or {}
    title = data.get("title")
    topic = data.get("topic")
    notes_md = data.get("notes_md")
    code_examples = data.get("code_examples")
    practice_exercises = data.get("practice_exercises")
    downloadable_materials = data.get("downloadable_materials")
    quiz_questions = data.get("quiz_questions")
    status = data.get("status")

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM mentor_lessons WHERE id = ?", (lesson_id,))
    l_row = cursor.fetchone()
    if not l_row:
        conn.close()
        return jsonify({"error": "Lesson not found"}), 404

    l_dict = dict(l_row)
    new_title = title if title is not None else l_dict["title"]
    new_topic = topic if topic is not None else l_dict["topic"]
    new_notes = notes_md if notes_md is not None else l_dict["notes_md"]
    new_code = json.dumps(code_examples) if code_examples is not None else l_dict["code_examples_json"]
    new_practice = json.dumps(practice_exercises) if practice_exercises is not None else l_dict["practice_exercises_json"]
    new_downloads = json.dumps(downloadable_materials) if downloadable_materials is not None else l_dict["downloadable_materials_json"]
    new_quiz = json.dumps(quiz_questions) if quiz_questions is not None else l_dict["quiz_questions_json"]
    new_status = status if status is not None else l_dict["status"]

    cursor.execute("""
    UPDATE mentor_lessons SET
        title = ?, topic = ?, notes_md = ?, code_examples_json = ?,
        practice_exercises_json = ?, downloadable_materials_json = ?,
        quiz_questions_json = ?, status = ?, updated_at = CURRENT_TIMESTAMP
    WHERE id = ?
    """, (new_title, new_topic, new_notes, new_code, new_practice, new_downloads, new_quiz, new_status, lesson_id))
    conn.commit()
    conn.close()

    return jsonify({"message": "Lesson updated successfully!"})

# 8. Video Upload & Secure Streaming (Rule 4)
@app.route("/api/mentor/video/upload", methods=["POST"])
def mentor_upload_video():
    payload = verify_mentor_or_admin(request)
    if not payload:
        return jsonify({"error": "Authorization required."}), 401

    if 'file' not in request.files:
        return jsonify({"error": "No video file provided"}), 400

    file = request.files['file']
    if not file or file.filename == '':
        return jsonify({"error": "No file selected"}), 400

    lesson_id = request.form.get("lesson_id")
    title = request.form.get("title", "Lesson Video").strip()
    description = request.form.get("description", "").strip()
    duration_seconds = int(request.form.get("duration_seconds", 600))
    language = request.form.get("language", "English").strip()

    if not lesson_id:
        return jsonify({"error": "lesson_id is required"}), 400

    # Rule 4: Validate MIME type and size (<= 25MB)
    allowed_mimes = ["video/mp4", "video/webm"]
    mime_type = file.mimetype or mimetypes.guess_type(file.filename)[0] or "video/mp4"
    if mime_type not in allowed_mimes:
        return jsonify({"error": f"Invalid video format: '{mime_type}'. Only MP4 and WebM videos are permitted."}), 400

    # Read and check size
    file_bytes = file.read()
    file_size = len(file_bytes)
    max_size = 25 * 1024 * 1024
    if file_size > max_size:
        return jsonify({"error": f"Video size exceeds 25MB maximum limit ({round(file_size / (1024*1024), 2)}MB)."}), 400

    ext = "mp4" if "mp4" in mime_type else "webm"
    safe_name = f"mentor_video_l{lesson_id}_{uuid.uuid4().hex[:8]}.{ext}"
    upload_dir = os.path.join(app.static_folder, "uploads", "mentor_videos")
    os.makedirs(upload_dir, exist_ok=True)
    file_path = os.path.join(upload_dir, safe_name)

    with open(file_path, "wb") as f:
        f.write(file_bytes)

    # Save to database with processing_status = 'ready' (simulating instant ready pipeline)
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("""
    INSERT INTO mentor_videos (
        lesson_id, title, description, filename, file_path, file_size_bytes,
        mime_type, duration_seconds, language, processing_status
    )
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'ready')
    ON CONFLICT(lesson_id) DO UPDATE SET
        title = excluded.title,
        description = excluded.description,
        filename = excluded.filename,
        file_path = excluded.file_path,
        file_size_bytes = excluded.file_size_bytes,
        mime_type = excluded.mime_type,
        duration_seconds = excluded.duration_seconds,
        language = excluded.language,
        processing_status = 'ready',
        created_at = CURRENT_TIMESTAMP
    """, (
        int(lesson_id), title, description, safe_name, file_path, file_size,
        mime_type, duration_seconds, language
    ))
    video_id = cursor.lastrowid
    conn.commit()
    conn.close()

    return jsonify({
        "message": "Video uploaded and verified successfully!",
        "video": {
            "id": video_id,
            "lesson_id": int(lesson_id),
            "filename": safe_name,
            "file_size": file_size,
            "processing_status": "ready"
        }
    }), 201

# Secure Video Stream Token Generation & Streaming Endpoint (Rule 3 & 4)
@app.route("/api/mentor/video/token/<int:lesson_id>", methods=["GET"])
def get_video_streaming_token(lesson_id):
    payload = decode_token(request)
    if not payload:
        return jsonify({"error": "Authentication required."}), 401

    user_id = payload["user_id"]
    role = payload.get("role")
    is_preview = request.args.get("preview", "false").lower() == "true"

    conn = get_db_connection()
    cursor = conn.cursor()

    # Rule 3: Check assignment and published status
    cursor.execute("""
    SELECT ml.id, ml.status as lesson_status, mm.course_id, mc.status as course_status, mc.mentor_id
    FROM mentor_lessons ml
    JOIN mentor_modules mm ON ml.module_id = mm.id
    JOIN mentor_courses mc ON mm.course_id = mc.id
    WHERE ml.id = ?
    """, (lesson_id,))
    row = cursor.fetchone()
    if not row:
        conn.close()
        return jsonify({"error": "Lesson not found"}), 404

    r_dict = dict(row)
    course_id = r_dict["course_id"]
    mentor_id = r_dict["mentor_id"]

    if role == "STUDENT":
        # Check course published and assigned
        if r_dict["course_status"] != "PUBLISHED" or r_dict["lesson_status"] != "PUBLISHED":
            conn.close()
            return jsonify({"error": "Lesson is unpublished and unavailable."}), 403

        cursor.execute("SELECT id FROM mentor_course_assignments WHERE course_id = ? AND student_id = ?", (course_id, user_id))
        if not cursor.fetchone():
            conn.close()
            return jsonify({"error": "403 — Unauthorized. Course is not assigned to you."}), 403
    elif role == "MENTOR":
        if not is_preview and mentor_id != user_id:
            conn.close()
            return jsonify({"error": "403 — Unauthorized access."}), 403
    elif role != "ADMIN":
        conn.close()
        return jsonify({"error": "Access Denied"}), 403

    conn.close()
    token = generate_video_stream_token(lesson_id, user_id, expiry_seconds=3600)
    return jsonify({
        "stream_token": token,
        "stream_url": f"/api/mentor/video/stream/{token}",
        "expires_in_seconds": 3600
    })

@app.route("/api/mentor/video/stream/<token>", methods=["GET"])
def stream_mentor_video(token):
    res = validate_video_stream_token(token)
    if not res:
        return jsonify({"error": "403 — Invalid or expired video streaming token."}), 403

    lesson_id, user_id = res
    conn = get_db_connection()
    cursor = conn.cursor()
    cursor.execute("SELECT file_path, mime_type, filename FROM mentor_videos WHERE lesson_id = ? AND processing_status = 'ready'", (lesson_id,))
    v_row = cursor.fetchone()
    conn.close()

    if not v_row or not os.path.exists(v_row["file_path"]):
        return jsonify({"error": "Video file not found or not ready."}), 404

    video_dir = os.path.dirname(v_row["file_path"])
    return send_from_directory(video_dir, v_row["filename"], mimetype=v_row["mime_type"])

# 9. Student Mentor Learning Views (Rule 3 & 5)
@app.route("/api/student/mentor-courses", methods=["GET"])
def student_get_assigned_mentor_courses():
    payload = verify_student(request)
    if not payload:
        return jsonify({"error": "Student authentication required."}), 401

    user_id = payload["user_id"]
    conn = get_db_connection()
    cursor = conn.cursor()

    # Rule 3: Only assigned and PUBLISHED courses
    cursor.execute("""
    SELECT mc.id, mc.title, mc.slug, mc.description, mc.subject, mc.updated_at,
           u.name as mentor_name, u.email as mentor_email,
           COUNT(DISTINCT mm.id) as total_modules,
           COUNT(DISTINCT ml.id) as total_lessons
    FROM mentor_course_assignments mca
    JOIN mentor_courses mc ON mca.course_id = mc.id
    JOIN users u ON mc.mentor_id = u.id
    LEFT JOIN mentor_modules mm ON mm.course_id = mc.id
    LEFT JOIN mentor_lessons ml ON ml.module_id = mm.id AND ml.status = 'PUBLISHED'
    WHERE mca.student_id = ? AND mc.status = 'PUBLISHED'
    GROUP BY mc.id
    ORDER BY mc.updated_at DESC
    """, (user_id,))
    courses = [dict(c) for c in cursor.fetchall()]

    for c in courses:
        c_id = c["id"]
        # Progress calculation
        cursor.execute("""
        SELECT COUNT(*) as comp_count
        FROM mentor_lesson_progress lp
        JOIN mentor_lessons ml ON lp.lesson_id = ml.id
        JOIN mentor_modules mm ON ml.module_id = mm.id
        WHERE lp.user_id = ? AND mm.course_id = ? AND lp.completed = 1
        """, (user_id, c_id))
        comp = cursor.fetchone()["comp_count"] or 0
        total = c["total_lessons"] or 1
        c["completed_lessons"] = comp
        c["progress_pct"] = min(100, int((comp / total) * 100))

    conn.close()
    return jsonify({"courses": courses})

@app.route("/api/student/mentor-courses/<slug>/lesson/<lesson_slug>", methods=["GET"])
def student_get_mentor_lesson(slug, lesson_slug):
    payload = decode_token(request)
    if not payload:
        return jsonify({"error": "Authentication required."}), 401

    user_id = payload["user_id"]
    role = payload.get("role")
    is_preview = request.args.get("preview", "false").lower() == "true" or request.headers.get("X-Admin-Preview") == "true"

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT * FROM mentor_courses WHERE slug = ?", (slug,))
    course = cursor.fetchone()
    if not course:
        conn.close()
        return jsonify({"error": "Course not found"}), 404

    c_dict = dict(course)
    course_id = c_dict["id"]
    mentor_id = c_dict["mentor_id"]

    if role == "STUDENT":
        # Enforce Rule 3: Must be assigned & PUBLISHED
        if c_dict["status"] != "PUBLISHED":
            conn.close()
            return jsonify({"error": "Course is unpublished."}), 403
        cursor.execute("SELECT id FROM mentor_course_assignments WHERE course_id = ? AND student_id = ?", (course_id, user_id))
        if not cursor.fetchone():
            conn.close()
            return jsonify({"error": "403 — Unauthorized. Course not assigned to you."}), 403

    val = int(lesson_slug) if str(lesson_slug).isdigit() else -1
    cursor.execute("""
    SELECT ml.*, mm.title as module_title, mm.course_id 
    FROM mentor_lessons ml
    JOIN mentor_modules mm ON ml.module_id = mm.id
    WHERE mm.course_id = ? AND (ml.slug = ? OR ml.id = ? OR ml.order_index = ?)
    """, (course_id, lesson_slug, val, val))
    lesson = cursor.fetchone()
    if not lesson:
        conn.close()
        return jsonify({"error": "Lesson not found"}), 404

    l_dict = dict(lesson)
    lesson_id = l_dict["id"]

    # Sanitize quiz: strip answers/explanations prior to submission
    raw_quiz = json.loads(l_dict.get("quiz_questions_json") or "[]")
    sanitized_quiz = []
    for q in raw_quiz:
        sq = dict(q)
        sq.pop("answer", None)
        sq.pop("explanation", None)
        sanitized_quiz.append(sq)

    # Fetch mentor profile
    mentor_profile = get_mentor_profile(conn, mentor_id)

    # Fetch lesson video metadata
    cursor.execute("SELECT id, title, duration_seconds, language, processing_status FROM mentor_videos WHERE lesson_id = ?", (lesson_id,))
    v_row = cursor.fetchone()
    video_meta = dict(v_row) if v_row else None

    # Fetch progress
    progress_info = {"completed": False, "watch_pct": 0, "quiz_score": 0, "practice_completed": False}
    if not is_preview:
        cursor.execute("SELECT * FROM mentor_lesson_progress WHERE user_id = ? AND lesson_id = ?", (user_id, lesson_id))
        p_row = cursor.fetchone()
        if p_row:
            progress_info = {
                "completed": bool(p_row["completed"]),
                "watch_pct": p_row["watch_pct"],
                "quiz_score": p_row["quiz_score"],
                "practice_completed": bool(p_row["practice_completed"]),
                "last_position_seconds": p_row["last_position_seconds"]
            }

    # Fetch curriculum module list for sidebar
    cursor.execute("SELECT id, title, slug, order_index FROM mentor_modules WHERE course_id = ? ORDER BY order_index ASC", (course_id,))
    modules = [dict(m) for m in cursor.fetchall()]
    for m in modules:
        cursor.execute("SELECT id, title, slug, order_index, status FROM mentor_lessons WHERE module_id = ? ORDER BY order_index ASC", (m["id"],))
        m["lessons"] = [dict(l) for l in cursor.fetchall()]

    conn.close()

    # Generate secure stream token if video is ready
    stream_token = generate_video_stream_token(lesson_id, user_id) if video_meta and video_meta.get("processing_status") == "ready" else None

    return jsonify({
        "course": c_dict,
        "mentor": mentor_profile,
        "lesson": {
            "id": l_dict["id"],
            "title": l_dict["title"],
            "slug": l_dict["slug"],
            "topic": l_dict["topic"],
            "notes_md": l_dict["notes_md"],
            "code_examples": json.loads(l_dict.get("code_examples_json") or "[]"),
            "practice_exercises": json.loads(l_dict.get("practice_exercises_json") or "[]"),
            "downloadable_materials": json.loads(l_dict.get("downloadable_materials_json") or "[]"),
            "quiz_questions": sanitized_quiz,
            "video": video_meta,
            "stream_token": stream_token,
            "stream_url": f"/api/mentor/video/stream/{stream_token}" if stream_token else None
        },
        "progress": progress_info,
        "modules": modules,
        "preview_mode": is_preview
    })

# 10. Behavior Event Tracking & Quiz Evaluation (Phase 4 & 5)
@app.route("/api/mentor/behavior-event", methods=["POST"])
def record_mentor_behavior_event():
    payload = decode_token(request)
    if not payload:
        return jsonify({"error": "Authentication required."}), 401

    user_id = payload["user_id"]
    data = request.json or {}
    event_type = data.get("event_type") or "VIDEO_WATCH"
    lesson_id = data.get("lesson_id")
    metadata = data.get("metadata", {})

    if not event_type:
        return jsonify({"error": "event_type required"}), 400

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
    INSERT INTO behavior_events (user_id, module_id, event_type, metadata_json, timestamp)
    VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
    """, (user_id, lesson_id, event_type, json.dumps(metadata)))

    # Update lesson progress if video watch event
    if lesson_id and "watch_pct" in metadata:
        watch_pct = max(0, min(100, int(metadata.get("watch_pct", 0))))
        time_spent = int(metadata.get("time_spent_seconds", 0))
        last_pos = float(metadata.get("last_position_seconds", 0.0))
        is_completed = 1 if watch_pct >= 90 else 0

        cursor.execute("""
        INSERT INTO mentor_lesson_progress (user_id, lesson_id, completed, watch_pct, time_spent_seconds, last_position_seconds, updated_at)
        VALUES (?, ?, ?, ?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(user_id, lesson_id) DO UPDATE SET
            completed = CASE WHEN excluded.completed = 1 THEN 1 ELSE mentor_lesson_progress.completed END,
            watch_pct = MAX(mentor_lesson_progress.watch_pct, excluded.watch_pct),
            time_spent_seconds = mentor_lesson_progress.time_spent_seconds + excluded.time_spent_seconds,
            last_position_seconds = excluded.last_position_seconds,
            updated_at = CURRENT_TIMESTAMP
        """, (user_id, lesson_id, is_completed, watch_pct, time_spent, last_pos))

    conn.commit()
    conn.close()

    return jsonify({"message": "Behavior event logged", "event_type": event_type})

@app.route("/api/mentor/lessons/<int:lesson_id>/submit-quiz", methods=["POST"])
def submit_mentor_lesson_quiz(lesson_id):
    payload = decode_token(request)
    if not payload:
        return jsonify({"error": "Authentication required."}), 401

    user_id = payload["user_id"]
    is_preview = request.args.get("preview", "false").lower() == "true" or request.headers.get("X-Admin-Preview") == "true"
    data = request.json or {}
    submitted_answers = data.get("answers", {})

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("SELECT quiz_questions_json, title, topic FROM mentor_lessons WHERE id = ?", (lesson_id,))
    l_row = cursor.fetchone()
    if not l_row:
        conn.close()
        return jsonify({"error": "Lesson not found"}), 404

    raw_questions = json.loads(l_row["quiz_questions_json"] or "[]")
    total_q = len(raw_questions)
    correct_count = 0
    results = []

    for idx, q in enumerate(raw_questions):
        q_id = str(q.get("id", idx + 1))
        user_ans = submitted_answers.get(q_id) or submitted_answers.get(str(idx)) or submitted_answers.get(idx)
        correct_ans = q.get("answer")
        is_corr = (user_ans is not None) and (str(user_ans).strip().lower() == str(correct_ans).strip().lower())

        if is_corr:
            correct_count += 1

        results.append({
            "id": q.get("id", idx + 1),
            "question": q.get("question"),
            "user_answer": user_ans,
            "correct_answer": correct_ans,
            "is_correct": is_corr,
            "explanation": q.get("explanation", "")
        })

    score = int(round((correct_count / total_q * 100))) if total_q > 0 else 100
    passed = score >= 70

    if not is_preview:
        completed_val = 1 if passed else 0
        cursor.execute("""
        INSERT INTO mentor_lesson_progress (user_id, lesson_id, completed, quiz_score, updated_at)
        VALUES (?, ?, ?, ?, CURRENT_TIMESTAMP)
        ON CONFLICT(user_id, lesson_id) DO UPDATE SET
            completed = CASE WHEN excluded.completed = 1 THEN 1 ELSE mentor_lesson_progress.completed END,
            quiz_score = MAX(mentor_lesson_progress.quiz_score, excluded.quiz_score),
            updated_at = CURRENT_TIMESTAMP
        """, (user_id, lesson_id, completed_val, score))

        # Log behavior event
        cursor.execute("""
        INSERT INTO behavior_events (user_id, module_id, event_type, metadata_json)
        VALUES (?, ?, 'QUIZ_ATTEMPT', ?)
        """, (user_id, lesson_id, json.dumps({"score": score, "passed": passed, "correct_count": correct_count, "total": total_q})))

        # Update Learning Debt and Recommendations (Phase 5)
        concept_name = f"Topic: {l_row['topic'] or l_row['title']}"
        if passed:
            cursor.execute("""
            INSERT INTO learning_debt (user_id, course_id, concept_name, mastery_pct, learning_debt_pct, reason, status)
            VALUES (?, 999, ?, ?, 0, 'Mastery demonstrated on mentor lesson quiz.', 'Mastered')
            ON CONFLICT(user_id, course_id, concept_name) DO UPDATE SET
                mastery_pct = excluded.mastery_pct,
                learning_debt_pct = 0,
                status = 'Mastered',
                updated_at = CURRENT_TIMESTAMP
            """, (user_id, concept_name, score))
        else:
            debt_val = 100 - score
            cursor.execute("""
            INSERT INTO learning_debt (user_id, course_id, concept_name, mastery_pct, learning_debt_pct, reason, status)
            VALUES (?, 999, ?, ?, ?, 'Weakness detected in mentor lesson quiz.', 'Unresolved')
            ON CONFLICT(user_id, course_id, concept_name) DO UPDATE SET
                mastery_pct = excluded.mastery_pct,
                learning_debt_pct = excluded.learning_debt_pct,
                status = 'Unresolved',
                updated_at = CURRENT_TIMESTAMP
            """, (user_id, concept_name, score, debt_val))

            # Generate recovery recommendation with stored reason
            cursor.execute("SELECT mentor_id FROM mentor_courses mc JOIN mentor_modules mm ON mm.course_id = mc.id JOIN mentor_lessons ml ON ml.module_id = mm.id WHERE ml.id = ?", (lesson_id,))
            m_res = cursor.fetchone()
            m_id = m_res["mentor_id"] if m_res else 1

            cursor.execute("""
            INSERT INTO mentor_recommendations (user_id, mentor_id, lesson_id, recommendation_type, title, reason, action_link)
            VALUES (?, ?, ?, 'RECOVERY_QUIZ', ?, ?, ?)
            """, (
                user_id, m_id, lesson_id,
                f"Review & Recovery: {l_row['title']}",
                f"Quiz score was {score}%. Recommended to rewatch lecture segment and consult Lesson AI Tutor before retaking.",
                f"#/mentor-lesson/{lesson_id}"
            ))

        conn.commit()

    conn.close()

    return jsonify({
        "score": score,
        "passed": passed,
        "correct_count": correct_count,
        "total_questions": total_q,
        "results": results,
        "preview_mode": is_preview
    })

# 11. Lesson Grounded AI Tutor (Rule 7)
@app.route("/api/mentor/ai-tutor", methods=["POST"])
def mentor_lesson_ai_tutor():
    data = request.json or {}
    question = (data.get("question") or "").strip()
    lesson_id = data.get("lesson_id")
    language = data.get("language", "English")

    if not question:
        return jsonify({"error": "Question is required."}), 400

    conn = get_db_connection()
    cursor = conn.cursor()

    cursor.execute("""
    SELECT ml.title, ml.topic, ml.notes_md, ml.code_examples_json, mv.description as video_desc, u.name as mentor_name
    FROM mentor_lessons ml
    LEFT JOIN mentor_videos mv ON mv.lesson_id = ml.id
    LEFT JOIN mentor_modules mm ON ml.module_id = mm.id
    LEFT JOIN mentor_courses mc ON mm.course_id = mc.id
    LEFT JOIN users u ON mc.mentor_id = u.id
    WHERE ml.id = ?
    """, (lesson_id,))
    row = cursor.fetchone()
    conn.close()

    if not row:
        return jsonify({"error": "Lesson context not found"}), 404

    lesson_title = row["title"]
    topic = row["topic"]
    notes = row["notes_md"] or ""
    code_examples = json.loads(row["code_examples_json"] or "[]")
    mentor_name = row["mentor_name"] or "Mentor"

    q_lower = question.lower()
    
    # Check if answer is contained in lesson notes or topic (Rule 7)
    is_content_relevant = any(w in q_lower for w in topic.lower().split()) or any(w in q_lower for w in lesson_title.lower().split()) or ("python" in q_lower or "code" in q_lower or "example" in q_lower or "quiz" in q_lower or "practice" in q_lower or len(q_lower) > 3)

    # Tamil handling
    if language == "Tamil" or "tamil" in q_lower:
        ans = f"**[Tamil Lesson AI Tutor — {mentor_name}]**\n\nIdhu **{lesson_title} ({topic})** lesson pathina vilakkam:\n\nMentor {mentor_name} notes-la explain panni irukanga: Concept logic and practice problems step-by-step apply pannunga."
    elif "example" in q_lower or "code" in q_lower or "practice" in q_lower:
        example_code = code_examples[0].get("code", "def solution():\n    return 'Verified implementation'") if code_examples else "# Implementation Example\nimport numpy as np\nprint('Vectorized logic ready')"
        ans = f"According to **{mentor_name}**'s lesson notes on **{topic}**:\n\n```python\n{example_code}\n```\n\n*Applied directly from lesson code examples.*"
    elif "simple" in q_lower or "simply" in q_lower:
        ans = f"**Simple Explanation ({mentor_name}):** Think of **{topic}** as building structured blocks. {notes[:150]}..."
    else:
        ans = f"Based on approved lesson content for **{lesson_title}** by **{mentor_name}**:\n\n{notes[:250]}...\n\n💡 **Approved Citation:** Lesson Notes ({topic})"

    return jsonify({
        "answer": ans,
        "mentor_name": mentor_name,
        "lesson_title": lesson_title,
        "language": language,
        "grounded": True
    })

# 12. Mentor Student Analytics & Gaps (Phase 5)
@app.route("/api/mentor/analytics/student/<int:student_id>", methods=["GET"])
def mentor_student_gap_analytics(student_id):
    payload = verify_mentor_or_admin(request)
    if not payload:
        return jsonify({"error": "Authorization required."}), 401

    mentor_id = payload["user_id"]
    role = payload.get("role")
    conn = get_db_connection()

    if role != "ADMIN" and not verify_mentor_student_assignment(conn, mentor_id, student_id):
        conn.close()
        return jsonify({"error": "403 — Unauthorized."}), 403

    cursor = conn.cursor()
    
    # Concept debts
    cursor.execute("SELECT * FROM learning_debt WHERE user_id = ? ORDER BY learning_debt_pct DESC", (student_id,))
    debts = [dict(r) for r in cursor.fetchall()]

    # Recommendations
    cursor.execute("SELECT * FROM mentor_recommendations WHERE user_id = ? ORDER BY created_at DESC", (student_id,))
    recommendations = [dict(r) for r in cursor.fetchall()]

    # Lesson progress summary
    cursor.execute("""
    SELECT ml.id as lesson_id, ml.title as lesson_title, ml.topic,
           lp.completed, lp.watch_pct, lp.time_spent_seconds, lp.quiz_score, lp.updated_at
    FROM mentor_lesson_progress lp
    JOIN mentor_lessons ml ON lp.lesson_id = ml.id
    WHERE lp.user_id = ?
    ORDER BY lp.updated_at DESC
    """, (student_id,))
    lessons_progress = [dict(r) for r in cursor.fetchall()]

    conn.close()

    return jsonify({
        "student_id": student_id,
        "learning_debts": debts,
        "recommendations": recommendations,
        "lessons_progress": lessons_progress
    })

@app.route("/")
def index():
    return render_template("index.html")

if __name__ == "__main__":
    import seed
    seed.seed_demo_data()
    print("Starting DEDCODE LearnDebt AI Server on http://localhost:5050 ...")
    app.run(host="0.0.0.0", port=5050, debug=False)
