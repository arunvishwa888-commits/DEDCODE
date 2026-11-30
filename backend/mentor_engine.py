import json
import sqlite3
import hmac
import hashlib
import time
import base64
from typing import Dict, List, Optional, Tuple, Any

HMAC_VIDEO_SECRET = "dedcode-mentor-video-stream-key-2026"

def get_student_learning_profile(conn: sqlite3.Connection, user_id: int) -> Optional[Dict[str, Any]]:
    """Fetches the detailed student learning profile from student_profiles table."""
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM student_profiles WHERE user_id = ?", (user_id,))
    row = cursor.fetchone()
    if not row:
        return None
    
    p = dict(row)
    return {
        "id": p["id"],
        "user_id": p["user_id"],
        "degree_course": p.get("degree_course") or "",
        "skill_level": (p.get("skill_level") or "BEGINNER").upper(),
        "technical_skills": json.loads(p.get("technical_skills_json") or "[]"),
        "interests": json.loads(p.get("interests_json") or "[]"),
        "preferred_subjects": json.loads(p.get("preferred_subjects_json") or "[]"),
        "career_interest": p.get("career_interest") or "",
        "preferred_language": p.get("preferred_language") or "English",
        "learning_preference": p.get("learning_preference") or "practical",
        "programming_knowledge": json.loads(p.get("programming_knowledge_json") or "[]"),
        "goals_text": p.get("goals_text") or "",
        "target_topics": json.loads(p.get("target_topics_json") or "[]"),
        "onboarding_completed": bool(p.get("onboarding_completed", 0)),
        "created_at": p.get("created_at"),
        "updated_at": p.get("updated_at")
    }

def save_student_learning_profile(conn: sqlite3.Connection, user_id: int, data: Dict[str, Any]) -> Dict[str, Any]:
    """Saves or updates the detailed student learning profile."""
    cursor = conn.cursor()
    degree_course = data.get("degree_course") or data.get("degreeCourse") or ""
    skill_level = (data.get("skill_level") or data.get("skillLevel") or "BEGINNER").upper()
    technical_skills = data.get("technical_skills") or data.get("technicalSkills") or []
    interests = data.get("interests") or []
    preferred_subjects = data.get("preferred_subjects") or data.get("preferredSubjects") or []
    career_interest = data.get("career_interest") or data.get("careerInterest") or ""
    preferred_language = data.get("preferred_language") or data.get("preferredLanguage") or "English"
    learning_preference = data.get("learning_preference") or data.get("learningPreference") or "practical"
    programming_knowledge = data.get("programming_knowledge") or data.get("programmingKnowledge") or []
    goals_text = data.get("goals_text") or data.get("goalsText") or data.get("learning_goal") or ""
    target_topics = data.get("target_topics") or data.get("targetTopics") or []

    cursor.execute("""
    INSERT INTO student_profiles (
        user_id, degree_course, skill_level, technical_skills_json,
        interests_json, preferred_subjects_json, career_interest,
        preferred_language, learning_preference, programming_knowledge_json,
        goals_text, target_topics_json, onboarding_completed, updated_at
    )
    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 1, CURRENT_TIMESTAMP)
    ON CONFLICT(user_id) DO UPDATE SET
        degree_course = excluded.degree_course,
        skill_level = excluded.skill_level,
        technical_skills_json = excluded.technical_skills_json,
        interests_json = excluded.interests_json,
        preferred_subjects_json = excluded.preferred_subjects_json,
        career_interest = excluded.career_interest,
        preferred_language = excluded.preferred_language,
        learning_preference = excluded.learning_preference,
        programming_knowledge_json = excluded.programming_knowledge_json,
        goals_text = excluded.goals_text,
        target_topics_json = excluded.target_topics_json,
        onboarding_completed = 1,
        updated_at = CURRENT_TIMESTAMP
    """, (
        user_id,
        degree_course,
        skill_level,
        json.dumps(technical_skills),
        json.dumps(interests),
        json.dumps(preferred_subjects),
        career_interest,
        preferred_language,
        learning_preference,
        json.dumps(programming_knowledge),
        goals_text,
        json.dumps(target_topics)
    ))
    conn.commit()
    return get_student_learning_profile(conn, user_id)

def get_mentor_active_student_count(conn: sqlite3.Connection, mentor_id: int) -> int:
    """Returns number of active student assignments for a mentor."""
    cursor = conn.cursor()
    cursor.execute("""
    SELECT COUNT(DISTINCT student_id) as cnt 
    FROM mentor_assignments 
    WHERE mentor_id = ? AND status = 'ACTIVE'
    """, (mentor_id,))
    row = cursor.fetchone()
    return row["cnt"] if row else 0

def get_mentor_profile(conn: sqlite3.Connection, user_id: int) -> Optional[Dict[str, Any]]:
    """Gets mentor profile details with live active capacity and stats."""
    cursor = conn.cursor()
    cursor.execute("""
    SELECT mp.*, u.name, u.email, u.profile_image 
    FROM mentor_profiles mp
    JOIN users u ON mp.user_id = u.id
    WHERE mp.user_id = ?
    """, (user_id,))
    row = cursor.fetchone()
    if not row:
        return None
    
    m = dict(row)
    active_students = get_mentor_active_student_count(conn, user_id)
    capacity = m.get("capacity") if m.get("capacity") is not None else 10
    remaining_capacity = max(0, capacity - active_students)

    return {
        "id": m["id"],
        "user_id": m["user_id"],
        "name": m["name"],
        "email": m["email"],
        "profile_image": m.get("profile_image"),
        "specialization": m.get("specialization") or "Mentor",
        "bio": m.get("bio") or "",
        "subjects": json.loads(m.get("subjects_json") or "[]"),
        "skill_levels": json.loads(m.get("skill_levels_json") or "[]"),
        "languages": json.loads(m.get("languages_json") or "[]"),
        "capacity": capacity,
        "active_students": active_students,
        "remaining_capacity": remaining_capacity,
        "is_active": bool(m.get("is_active", 1)),
        "is_full": remaining_capacity == 0
    }

def list_mentors(conn: sqlite3.Connection, active_only: bool = True) -> List[Dict[str, Any]]:
    """Lists all mentors with their current capacity and profile."""
    cursor = conn.cursor()
    if active_only:
        cursor.execute("SELECT user_id FROM mentor_profiles WHERE is_active = 1")
    else:
        cursor.execute("SELECT user_id FROM mentor_profiles")
    
    mentors = []
    for r in cursor.fetchall():
        p = get_mentor_profile(conn, r["user_id"])
        if p:
            mentors.append(p)
    return mentors

def score_mentor_match(profile: Dict[str, Any], mentor: Dict[str, Any]) -> Tuple[float, List[str]]:
    """
    Computes a match score (0-100) between a student learning profile and a mentor.
    Returns (score, reasons).
    """
    score = 0.0
    reasons = []

    # 1. Subject & Interest Overlap (Max 40 pts)
    student_subjects = set(s.lower() for s in profile.get("preferred_subjects", []))
    student_interests = set(i.lower() for i in profile.get("interests", []))
    combined_student_interests = student_subjects.union(student_interests)
    mentor_subjects = [s.lower() for s in mentor.get("subjects", [])]

    matched_subjects = []
    for ms in mentor.get("subjects", []):
        if ms.lower() in combined_student_interests:
            matched_subjects.append(ms)
        elif any(cs in ms.lower() or ms.lower() in cs for cs in combined_student_interests):
            matched_subjects.append(ms)

    if matched_subjects:
        subject_pts = min(40.0, len(matched_subjects) * 15.0)
        score += subject_pts
        reasons.append(f"Direct subject match in {', '.join(matched_subjects[:3])} (+{int(subject_pts)} pts)")
    else:
        score += 10.0
        reasons.append("General curriculum & programming guidance alignment (+10 pts)")

    # 2. Skill Level Match (Max 25 pts)
    student_level = profile.get("skill_level", "BEGINNER").upper()
    mentor_levels = [l.upper() for l in mentor.get("skill_levels", [])]

    if student_level in mentor_levels:
        score += 25.0
        reasons.append(f"Teaches target proficiency level: {student_level} (+25 pts)")
    elif "BEGINNER" in mentor_levels and student_level == "INTERMEDIATE":
        score += 15.0
        reasons.append("Foundational to intermediate transition coaching (+15 pts)")
    else:
        score += 5.0

    # 3. Language Match (Max 20 pts)
    student_lang = (profile.get("preferred_language") or "English").lower()
    mentor_langs = [l.lower() for l in mentor.get("languages", [])]

    if student_lang in mentor_langs:
        score += 20.0
        reasons.append(f"Speaks preferred instructional language: {profile.get('preferred_language')} (+20 pts)")
    elif "english" in mentor_langs:
        score += 12.0
        reasons.append("English instruction compatibility (+12 pts)")

    # 4. Learning Preference & Career Alignment (Max 15 pts)
    student_pref = (profile.get("learning_preference") or "").lower()
    student_career = (profile.get("career_interest") or "").lower()
    mentor_spec = (mentor.get("specialization") or "").lower()
    mentor_bio = (mentor.get("bio") or "").lower()

    if student_career and (student_career in mentor_spec or student_career in mentor_bio):
        score += 15.0
        reasons.append(f"Specializes in your career target: {profile.get('career_interest')} (+15 pts)")
    elif student_pref and (student_pref in mentor_bio or student_pref in mentor_spec):
        score += 10.0
        reasons.append(f"Matches your '{student_pref}' learning style (+10 pts)")
    else:
        score += 8.0

    final_score = min(99.0, max(20.0, score))
    return final_score, reasons

def allocate_mentor_for_student(
    conn: sqlite3.Connection,
    student_id: int,
    preferred_mentor_id: Optional[int] = None,
    assigned_by: str = "AUTO"
) -> Dict[str, Any]:
    """
    Allocates an active mentor to a student based on match score and available capacity.
    Preserves audit history by deactivating previous assignments.
    Falls back to 'UNASSIGNED' status if no mentor is available.
    """
    cursor = conn.cursor()
    profile = get_student_learning_profile(conn, student_id)
    if not profile:
        # Create a default beginner profile if none exists
        profile = save_student_learning_profile(conn, student_id, {
            "degree_course": "Computer Science / Engineering",
            "skill_level": "BEGINNER",
            "preferred_subjects": ["Python Programming", "Machine Learning"],
            "preferred_language": "English",
            "learning_preference": "practical"
        })

    all_mentors = list_mentors(conn, active_only=True)
    if not all_mentors:
        return {
            "status": "UNASSIGNED",
            "message": "No active mentors configured in system. Student placed in unassigned queue.",
            "student_id": student_id,
            "mentor": None
        }

    # If admin explicitly provided preferred_mentor_id
    candidate_mentors = []
    if preferred_mentor_id:
        target = next((m for m in all_mentors if m["user_id"] == preferred_mentor_id), None)
        if target:
            candidate_mentors = [target]

    if not candidate_mentors:
        # Filter mentors with available capacity
        candidate_mentors = [m for m in all_mentors if m["remaining_capacity"] > 0]

    if not candidate_mentors:
        return {
            "status": "UNASSIGNED",
            "message": "All mentors are currently at maximum student capacity. Student queued for admin allocation.",
            "student_id": student_id,
            "mentor": None
        }

    # Score each candidate mentor
    scored_candidates = []
    for m in candidate_mentors:
        match_score, match_reasons = score_mentor_match(profile, m)
        scored_candidates.append({
            "mentor": m,
            "score": match_score,
            "reasons": match_reasons
        })

    # Sort by match score descending, then by remaining capacity
    scored_candidates.sort(key=lambda x: (x["score"], x["mentor"]["remaining_capacity"]), reverse=True)
    best_match = scored_candidates[0]
    chosen_mentor = best_match["mentor"]
    chosen_score = best_match["score"]
    chosen_reasons = best_match["reasons"]

    # Deactivate existing active assignments for this student
    cursor.execute("""
    UPDATE mentor_assignments 
    SET status = 'REASSIGNED', ended_at = CURRENT_TIMESTAMP
    WHERE student_id = ? AND status = 'ACTIVE'
    """, (student_id,))

    # Insert new active assignment
    cursor.execute("""
    INSERT INTO mentor_assignments (
        student_id, mentor_id, status, match_score, match_reasons_json, assigned_by, assigned_at
    )
    VALUES (?, ?, 'ACTIVE', ?, ?, ?, CURRENT_TIMESTAMP)
    """, (
        student_id,
        chosen_mentor["user_id"],
        chosen_score,
        json.dumps(chosen_reasons),
        assigned_by
    ))
    assignment_id = cursor.lastrowid
    conn.commit()

    return {
        "status": "ASSIGNED",
        "assignment_id": assignment_id,
        "student_id": student_id,
        "mentor_id": chosen_mentor["user_id"],
        "mentor_name": chosen_mentor["name"],
        "mentor_email": chosen_mentor["email"],
        "specialization": chosen_mentor["specialization"],
        "match_score": chosen_score,
        "match_reasons": chosen_reasons,
        "assigned_by": assigned_by,
        "assigned_at": time.strftime("%Y-%m-%d %H:%M:%S")
    }

def get_active_mentor_for_student(conn: sqlite3.Connection, student_id: int) -> Optional[Dict[str, Any]]:
    """Gets the currently active mentor assignment for a student."""
    cursor = conn.cursor()
    cursor.execute("""
    SELECT ma.*, u.name as mentor_name, u.email as mentor_email, u.profile_image,
           mp.specialization, mp.bio, mp.subjects_json, mp.languages_json
    FROM mentor_assignments ma
    JOIN users u ON ma.mentor_id = u.id
    LEFT JOIN mentor_profiles mp ON ma.mentor_id = mp.user_id
    WHERE ma.student_id = ? AND ma.status = 'ACTIVE'
    ORDER BY ma.assigned_at DESC LIMIT 1
    """, (student_id,))
    row = cursor.fetchone()
    if not row:
        return None
    
    r = dict(row)
    return {
        "assignment_id": r["id"],
        "student_id": r["student_id"],
        "mentor_id": r["mentor_id"],
        "mentor_name": r["mentor_name"],
        "name": r["mentor_name"],
        "full_name": r["mentor_name"],
        "mentor_email": r["mentor_email"],
        "email": r["mentor_email"],
        "profile_image": r.get("profile_image"),
        "specialization": r.get("specialization") or "Mentor",
        "bio": r.get("bio") or "",
        "subjects": json.loads(r.get("subjects_json") or "[]"),
        "languages": json.loads(r.get("languages_json") or "[]"),
        "match_score": r.get("match_score") or 0,
        "match_reasons": json.loads(r.get("match_reasons_json") or "[]"),
        "assigned_by": r.get("assigned_by") or "AUTO",
        "assigned_at": r.get("assigned_at")
    }

def verify_mentor_student_assignment(conn: sqlite3.Connection, mentor_id: int, student_id: int) -> bool:
    """
    NON-NEGOTIABLE RULE 2:
    A mentor can ONLY view, teach, or assign content to students with an ACTIVE record
    in mentor_assignments for that mentor.
    """
    cursor = conn.cursor()
    cursor.execute("""
    SELECT id FROM mentor_assignments 
    WHERE mentor_id = ? AND student_id = ? AND status = 'ACTIVE'
    """, (mentor_id, student_id))
    return bool(cursor.fetchone())

def get_mentor_students_list(conn: sqlite3.Connection, mentor_id: int) -> List[Dict[str, Any]]:
    """Returns all active students assigned to a specific mentor with their profiles & progress."""
    cursor = conn.cursor()
    cursor.execute("""
    SELECT ma.id as assignment_id, ma.assigned_at, ma.match_score, ma.match_reasons_json,
           u.id as student_id, u.name as student_name, u.email as student_email, u.streak_days, u.last_login_at,
           sp.degree_course, sp.skill_level, sp.career_interest, sp.preferred_language, sp.learning_preference,
           sp.technical_skills_json, sp.interests_json, sp.goals_text
    FROM mentor_assignments ma
    JOIN users u ON ma.student_id = u.id
    LEFT JOIN student_profiles sp ON u.id = sp.user_id
    WHERE ma.mentor_id = ? AND ma.status = 'ACTIVE'
    ORDER BY ma.assigned_at DESC
    """, (mentor_id,))
    
    students = []
    for r in cursor.fetchall():
        d = dict(r)
        s_id = d["student_id"]
        
        # Calculate overall mentor lesson progress for this student
        cursor.execute("""
        SELECT COUNT(*) as total_assigned,
               SUM(CASE WHEN completed = 1 THEN 1 ELSE 0 END) as completed_count,
               AVG(watch_pct) as avg_watch_pct,
               AVG(quiz_score) as avg_quiz_score
        FROM mentor_lesson_progress
        WHERE user_id = ?
        """, (s_id,))
        p_row = cursor.fetchone()
        
        total_assigned = p_row["total_assigned"] or 0
        completed_count = p_row["completed_count"] or 0
        avg_watch = round(p_row["avg_watch_pct"], 1) if (p_row and p_row["avg_watch_pct"] is not None) else 0
        avg_quiz = round(p_row["avg_quiz_score"], 1) if (p_row and p_row["avg_quiz_score"] is not None) else 0
        
        students.append({
            "student_id": s_id,
            "assignment_id": d["assignment_id"],
            "name": d["student_name"],
            "email": d["student_email"],
            "streak_days": d.get("streak_days", 0),
            "last_login_at": d.get("last_login_at"),
            "assigned_at": d.get("assigned_at"),
            "match_score": d.get("match_score"),
            "match_reasons": json.loads(d.get("match_reasons_json") or "[]"),
            "profile": {
                "degree_course": d.get("degree_course") or "Computer Science",
                "skill_level": d.get("skill_level") or "BEGINNER",
                "career_interest": d.get("career_interest") or "ML / Software Engineer",
                "preferred_language": d.get("preferred_language") or "English",
                "learning_preference": d.get("learning_preference") or "practical",
                "technical_skills": json.loads(d.get("technical_skills_json") or "[]"),
                "interests": json.loads(d.get("interests_json") or "[]"),
                "goals": d.get("goals_text") or ""
            },
            "progress": {
                "total_assigned": total_assigned,
                "completed_count": completed_count,
                "completion_rate_pct": int((completed_count / total_assigned * 100)) if total_assigned > 0 else 0,
                "avg_watch_pct": avg_watch,
                "avg_quiz_score": avg_quiz
            }
        })
    return students

def get_unassigned_students_list(conn: sqlite3.Connection) -> List[Dict[str, Any]]:
    """Fetches students without any ACTIVE mentor assignment (for admin queue)."""
    cursor = conn.cursor()
    cursor.execute("""
    SELECT u.id, u.name, u.email, u.created_at,
           sp.degree_course, sp.skill_level, sp.career_interest, sp.preferred_language, sp.preferred_subjects_json
    FROM users u
    LEFT JOIN student_profiles sp ON u.id = sp.user_id
    WHERE u.role = 'STUDENT'
      AND u.id NOT IN (
          SELECT student_id FROM mentor_assignments WHERE status = 'ACTIVE'
      )
    ORDER BY u.created_at DESC
    """)
    unassigned = []
    for r in cursor.fetchall():
        d = dict(r)
        unassigned.append({
            "id": d["id"],
            "name": d["name"],
            "email": d["email"],
            "registered_at": d["created_at"],
            "degree_course": d.get("degree_course") or "Not specified",
            "skill_level": d.get("skill_level") or "BEGINNER",
            "career_interest": d.get("career_interest") or "General",
            "preferred_language": d.get("preferred_language") or "English",
            "preferred_subjects": json.loads(d.get("preferred_subjects_json") or "[]")
        })
    return unassigned

# ================= SIGNED URL / STREAMING TOKEN GENERATION (RULE 4) =================

def generate_video_stream_token(lesson_id: int, user_id: int, expiry_seconds: int = 3600) -> str:
    """
    Generates a secure HMAC-signed time-limited token for video streaming.
    Ensures videos can NEVER be fetched without passing assignment & authorization checks.
    """
    expires_at = int(time.time()) + expiry_seconds
    payload_str = f"{lesson_id}:{user_id}:{expires_at}"
    signature = hmac.new(
        HMAC_VIDEO_SECRET.encode("utf-8"),
        payload_str.encode("utf-8"),
        hashlib.sha256
    ).hexdigest()
    raw_token = f"{payload_str}:{signature}"
    return base64.urlsafe_b64encode(raw_token.encode("utf-8")).decode("utf-8")

def validate_video_stream_token(token: str) -> Optional[Tuple[int, int]]:
    """
    Validates a video stream token.
    Returns (lesson_id, user_id) if valid and not expired, else None.
    """
    try:
        raw_token = base64.urlsafe_b64decode(token.encode("utf-8")).decode("utf-8")
        parts = raw_token.split(":")
        if len(parts) != 4:
            return None
        lesson_id_str, user_id_str, expires_at_str, signature = parts
        lesson_id = int(lesson_id_str)
        user_id = int(user_id_str)
        expires_at = int(expires_at_str)

        if time.time() > expires_at:
            return None  # Expired

        payload_str = f"{lesson_id}:{user_id}:{expires_at}"
        expected_sig = hmac.new(
            HMAC_VIDEO_SECRET.encode("utf-8"),
            payload_str.encode("utf-8"),
            hashlib.sha256
        ).hexdigest()

        if not hmac.compare_digest(signature, expected_sig):
            return None  # Signature mismatch

        return lesson_id, user_id
    except Exception:
        return None
