import sqlite3
import os
import hashlib

DB_PATH = os.path.join(os.path.dirname(__file__), "learndebt.db")

def get_db_connection():
    conn = sqlite3.connect(DB_PATH, timeout=30.0, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("PRAGMA busy_timeout = 30000")
        conn.execute("PRAGMA synchronous = NORMAL")
    except Exception:
        pass
    return conn

def init_db():
    conn = get_db_connection()
    cursor = conn.cursor()

    # 1. Users (STUDENT and ADMIN roles)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS users (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        email TEXT UNIQUE NOT NULL,
        password_hash TEXT,
        name TEXT NOT NULL,
        role TEXT NOT NULL DEFAULT 'STUDENT', -- STUDENT or ADMIN
        streak_days INTEGER DEFAULT 0,
        last_login_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        auth_provider TEXT DEFAULT 'EMAIL',
        provider_user_id TEXT,
        profile_image TEXT
    )
    """)

    # Ensure missing columns in users table are added safely for existing SQLite DBs
    cursor.execute("PRAGMA table_info(users)")
    usr_cols = [row[1] for row in cursor.fetchall()]
    if "auth_provider" not in usr_cols:
        cursor.execute("ALTER TABLE users ADD COLUMN auth_provider TEXT DEFAULT 'EMAIL'")
    if "provider_user_id" not in usr_cols:
        cursor.execute("ALTER TABLE users ADD COLUMN provider_user_id TEXT")
    if "profile_image" not in usr_cols:
        cursor.execute("ALTER TABLE users ADD COLUMN profile_image TEXT")
    if "credit_balance" not in usr_cols:
        cursor.execute("ALTER TABLE users ADD COLUMN credit_balance INTEGER DEFAULT 0")

    # 2. Subscriptions (One primary active subscription per user)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS subscriptions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER UNIQUE NOT NULL,
        plan_name TEXT NOT NULL DEFAULT 'Individual Learning',
        billing_cycle TEXT NOT NULL DEFAULT 'Monthly',
        price_inr INTEGER DEFAULT 499,
        status TEXT DEFAULT 'ACTIVE', -- ACTIVE, EXPIRED, CANCELLED
        start_date DATETIME DEFAULT CURRENT_TIMESTAMP,
        end_date DATETIME,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id)
    )
    """)

    # 2b. Student Learning Profile (Personalized Onboarding & Recommendation Engine)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS student_learning_profiles (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER UNIQUE NOT NULL,
        course_interests_json TEXT DEFAULT '[]',
        skills_json TEXT DEFAULT '[]',
        primary_career TEXT,
        secondary_careers_json TEXT DEFAULT '[]',
        coding_languages_json TEXT DEFAULT '[]',
        experience_level TEXT DEFAULT 'Beginner',
        learning_preferences_json TEXT DEFAULT '[]',
        learning_goal TEXT,
        onboarding_completed INTEGER DEFAULT 0,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id)
    )
    """)

    # 3. Courses (Applied ML, Data Science, FDE, Python)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS courses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        slug TEXT UNIQUE NOT NULL,
        title TEXT NOT NULL,
        description TEXT NOT NULL,
        category TEXT DEFAULT 'Software Engineering',
        difficulty TEXT DEFAULT 'Intermediate',
        level TEXT DEFAULT 'Intermediate',
        duration TEXT DEFAULT '12 Weeks',
        thumbnail_url TEXT,
        status TEXT DEFAULT 'PUBLISHED',
        is_published INTEGER DEFAULT 1,
        learning_outcomes_json TEXT,
        skills_covered_json TEXT DEFAULT '[]',
        career_paths_json TEXT DEFAULT '[]',
        prerequisites_json TEXT DEFAULT '[]',
        recommended_before_json TEXT DEFAULT '[]',
        recommended_after_json TEXT DEFAULT '[]',
        coding_languages_json TEXT DEFAULT '[]',
        estimated_duration TEXT DEFAULT '12 Weeks',
        price_inr INTEGER DEFAULT 2000,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # Ensure missing columns in courses table are added safely for existing SQLite DBs
    cursor.execute("PRAGMA table_info(courses)")
    existing_cols = [row[1] for row in cursor.fetchall()]
    if "category" not in existing_cols:
        cursor.execute("ALTER TABLE courses ADD COLUMN category TEXT DEFAULT 'Software Engineering'")
    if "difficulty" not in existing_cols:
        cursor.execute("ALTER TABLE courses ADD COLUMN difficulty TEXT DEFAULT 'Intermediate'")
    if "status" not in existing_cols:
        cursor.execute("ALTER TABLE courses ADD COLUMN status TEXT DEFAULT 'PUBLISHED'")
    if "created_at" not in existing_cols:
        cursor.execute("ALTER TABLE courses ADD COLUMN created_at DATETIME")
    if "updated_at" not in existing_cols:
        cursor.execute("ALTER TABLE courses ADD COLUMN updated_at DATETIME")
    if "skills_covered_json" not in existing_cols:
        cursor.execute("ALTER TABLE courses ADD COLUMN skills_covered_json TEXT DEFAULT '[]'")
    if "career_paths_json" not in existing_cols:
        cursor.execute("ALTER TABLE courses ADD COLUMN career_paths_json TEXT DEFAULT '[]'")
    if "prerequisites_json" not in existing_cols:
        cursor.execute("ALTER TABLE courses ADD COLUMN prerequisites_json TEXT DEFAULT '[]'")
    if "recommended_before_json" not in existing_cols:
        cursor.execute("ALTER TABLE courses ADD COLUMN recommended_before_json TEXT DEFAULT '[]'")
    if "recommended_after_json" not in existing_cols:
        cursor.execute("ALTER TABLE courses ADD COLUMN recommended_after_json TEXT DEFAULT '[]'")
    if "coding_languages_json" not in existing_cols:
        cursor.execute("ALTER TABLE courses ADD COLUMN coding_languages_json TEXT DEFAULT '[]'")
    if "estimated_duration" not in existing_cols:
        cursor.execute("ALTER TABLE courses ADD COLUMN estimated_duration TEXT DEFAULT '12 Weeks'")
    if "price_inr" not in existing_cols:
        cursor.execute("ALTER TABLE courses ADD COLUMN price_inr INTEGER DEFAULT 2000")
    if "instructor_name" not in existing_cols:
        cursor.execute("ALTER TABLE courses ADD COLUMN instructor_name TEXT DEFAULT 'DEDCODE Faculty'")
    if "learning_style" not in existing_cols:
        cursor.execute("ALTER TABLE courses ADD COLUMN learning_style TEXT DEFAULT 'Project-based'")

    # 3b. Credit Transactions Ledger
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS credit_transactions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        module_id INTEGER,
        course_id INTEGER,
        amount INTEGER NOT NULL,
        type TEXT NOT NULL, -- 'MODULE_COMPLETION', 'COURSE_REDEMPTION', 'ADMIN_ADJUSTMENT', 'REFUND_REVERSAL'
        description TEXT NOT NULL,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id),
        FOREIGN KEY (module_id) REFERENCES modules(id),
        FOREIGN KEY (course_id) REFERENCES courses(id)
    )
    """)

    cursor.execute("""
    CREATE UNIQUE INDEX IF NOT EXISTS idx_credit_module_reward
    ON credit_transactions(user_id, module_id)
    WHERE type = 'MODULE_COMPLETION'
    """)

    # 4. Enrollments (Links Students to Courses & Subscription)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS enrollments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        course_id INTEGER NOT NULL,
        subscription_id INTEGER,
        enrolled_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        progress_pct INTEGER DEFAULT 0,
        status TEXT DEFAULT 'ACTIVE', -- ACTIVE, COMPLETED, CANCELLED
        last_accessed_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        completed_at DATETIME,
        UNIQUE(user_id, course_id),
        FOREIGN KEY (user_id) REFERENCES users(id),
        FOREIGN KEY (course_id) REFERENCES courses(id),
        FOREIGN KEY (subscription_id) REFERENCES subscriptions(id)
    )
    """)

    # Ensure completed_at column exists in enrollments
    cursor.execute("PRAGMA table_info(enrollments)")
    enr_cols = [row[1] for row in cursor.fetchall()]
    if "completed_at" not in enr_cols:
        cursor.execute("ALTER TABLE enrollments ADD COLUMN completed_at DATETIME")

    # 5. Modules
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS modules (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        course_id INTEGER NOT NULL,
        slug TEXT NOT NULL,
        title TEXT NOT NULL,
        description TEXT,
        order_index INTEGER DEFAULT 1,
        is_unlocked INTEGER DEFAULT 0,
        key_concepts_json TEXT DEFAULT '[]',
        content TEXT,
        passing_score INTEGER DEFAULT 70,
        learning_objectives_json TEXT DEFAULT '[]',
        estimated_duration TEXT DEFAULT '45 mins',
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(course_id, order_index),
        FOREIGN KEY (course_id) REFERENCES courses(id)
    )
    """)

    cursor.execute("PRAGMA table_info(modules)")
    mod_cols = [row[1] for row in cursor.fetchall()]
    if "key_concepts_json" not in mod_cols:
        cursor.execute("ALTER TABLE modules ADD COLUMN key_concepts_json TEXT DEFAULT '[]'")
    if "content" not in mod_cols:
        cursor.execute("ALTER TABLE modules ADD COLUMN content TEXT")
    if "passing_score" not in mod_cols:
        cursor.execute("ALTER TABLE modules ADD COLUMN passing_score INTEGER DEFAULT 70")
    if "learning_objectives_json" not in mod_cols:
        cursor.execute("ALTER TABLE modules ADD COLUMN learning_objectives_json TEXT DEFAULT '[]'")
    if "estimated_duration" not in mod_cols:
        cursor.execute("ALTER TABLE modules ADD COLUMN estimated_duration TEXT DEFAULT '45 mins'")
    if "created_at" not in mod_cols:
        cursor.execute("ALTER TABLE modules ADD COLUMN created_at DATETIME")
    if "updated_at" not in mod_cols:
        cursor.execute("ALTER TABLE modules ADD COLUMN updated_at DATETIME")

    # 5b. Flexible Module Content Items (Text, Video, PDF, Image, Code, Resource, Quiz)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS module_content_items (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        module_id INTEGER NOT NULL,
        item_type TEXT NOT NULL, -- 'TEXT', 'VIDEO', 'PDF', 'IMAGE', 'CODE', 'RESOURCE', 'QUIZ'
        title TEXT NOT NULL,
        content_data_json TEXT NOT NULL DEFAULT '{}',
        order_index INTEGER DEFAULT 1,
        is_required INTEGER DEFAULT 1,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (module_id) REFERENCES modules(id)
    )
    """)

    # 5c. Content Item Progress Tracking (e.g. video watch % threshold 90%, reading completion)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS content_item_progress (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        content_item_id INTEGER NOT NULL,
        module_id INTEGER NOT NULL,
        completed INTEGER DEFAULT 0,
        progress_pct INTEGER DEFAULT 0,
        last_position_seconds REAL DEFAULT 0,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(user_id, content_item_id),
        FOREIGN KEY (user_id) REFERENCES users(id),
        FOREIGN KEY (content_item_id) REFERENCES module_content_items(id),
        FOREIGN KEY (module_id) REFERENCES modules(id)
    )
    """)

    # 5d. System Settings / Config (Passing score, credit reward, video watched threshold)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS system_settings (
        key TEXT PRIMARY KEY,
        value TEXT NOT NULL,
        description TEXT,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    """)

    cursor.execute("INSERT OR IGNORE INTO system_settings (key, value, description) VALUES ('module_credit_reward', '3', 'Credits awarded per completed module')")
    cursor.execute("INSERT OR IGNORE INTO system_settings (key, value, description) VALUES ('default_passing_score', '70', 'Default passing percentage for module quizzes')")
    cursor.execute("INSERT OR IGNORE INTO system_settings (key, value, description) VALUES ('video_watch_threshold_pct', '90', 'Percentage of video required to mark as watched')")

    # 6. Videos (Hardened IIT / NPTEL Metadata & Embeds — Strictly 1 Video per Module)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS videos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        module_id INTEGER UNIQUE NOT NULL,
        title TEXT NOT NULL,
        provider TEXT DEFAULT 'youtube',
        video_id TEXT NOT NULL,
        video_url TEXT NOT NULL,
        embed_url TEXT NOT NULL,
        professor TEXT NOT NULL,
        institution TEXT NOT NULL,
        source TEXT DEFAULT 'NPTEL / Official IIT Channel',
        duration TEXT DEFAULT '25:40',
        transcript TEXT NOT NULL,
        is_embeddable INTEGER DEFAULT 1,
        FOREIGN KEY (module_id) REFERENCES modules(id)
    )
    """)

    # 7. Assessments
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS assessments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        module_id INTEGER NOT NULL,
        questions_json TEXT NOT NULL,
        FOREIGN KEY (module_id) REFERENCES modules(id)
    )
    """)

    # 8. Learning Progress (Module-level completion & scores)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS learning_progress (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        course_id INTEGER NOT NULL,
        module_id INTEGER NOT NULL,
        completed INTEGER DEFAULT 0,
        score INTEGER DEFAULT 0,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(user_id, module_id),
        FOREIGN KEY (user_id) REFERENCES users(id),
        FOREIGN KEY (course_id) REFERENCES courses(id),
        FOREIGN KEY (module_id) REFERENCES modules(id)
    )
    """)

    # 9. Learning Debt
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS learning_debt (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        course_id INTEGER NOT NULL,
        concept_name TEXT NOT NULL,
        mastery_pct INTEGER DEFAULT 50,
        learning_debt_pct INTEGER DEFAULT 50,
        reason TEXT NOT NULL,
        status TEXT DEFAULT 'Unresolved',
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(user_id, course_id, concept_name),
        FOREIGN KEY (user_id) REFERENCES users(id),
        FOREIGN KEY (course_id) REFERENCES courses(id)
    )
    """)

    # 10. Projects (Project-based progression mapped to 2-module pairs)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS projects (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        course_id INTEGER NOT NULL,
        project_number INTEGER DEFAULT 1,
        title TEXT NOT NULL,
        description TEXT NOT NULL,
        objective TEXT,
        what_to_build TEXT,
        concepts_used_json TEXT,
        requirements_json TEXT NOT NULL,
        tasks_json TEXT,
        expected_output TEXT,
        test_cases_json TEXT,
        hints_json TEXT,
        starter_code TEXT NOT NULL,
        is_final INTEGER DEFAULT 0,
        prereq_module_index_1 INTEGER DEFAULT 1,
        prereq_module_index_2 INTEGER DEFAULT 2,
        builds_on_project_id INTEGER,
        unlocked_after_module_index INTEGER DEFAULT 2,
        FOREIGN KEY (course_id) REFERENCES courses(id),
        FOREIGN KEY (builds_on_project_id) REFERENCES projects(id)
    )
    """)

    # 11. Project Progress
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS project_progress (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        project_id INTEGER NOT NULL,
        status TEXT DEFAULT 'Unlocked',
        code TEXT,
        score INTEGER DEFAULT 0,
        ai_feedback TEXT,
        test_results_json TEXT,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(user_id, project_id),
        FOREIGN KEY (user_id) REFERENCES users(id),
        FOREIGN KEY (project_id) REFERENCES projects(id)
    )
    """)

    # 12. Chat Messages
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS chat_messages (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        module_id INTEGER NOT NULL,
        question TEXT NOT NULL,
        answer TEXT NOT NULL,
        sources_json TEXT,
        language TEXT DEFAULT 'English',
        timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id),
        FOREIGN KEY (module_id) REFERENCES modules(id)
    )
    """)

    # 13. Behavior Events
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS behavior_events (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        module_id INTEGER,
        event_type TEXT NOT NULL,
        metadata_json TEXT,
        timestamp DATETIME DEFAULT CURRENT_TIMESTAMP
    )
    """)

    # 14. Activity Logs (Real Activity Log for Students)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS activity_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        action_type TEXT NOT NULL,
        description TEXT NOT NULL,
        metadata_json TEXT,
        timestamp DATETIME DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id)
    )
    """)

    cursor.execute("PRAGMA table_info(activity_logs)")
    act_cols = [row[1] for row in cursor.fetchall()]
    if "metadata_json" not in act_cols:
        cursor.execute("ALTER TABLE activity_logs ADD COLUMN metadata_json TEXT")

    # ================= MENTOR-LED PERSONALIZED LEARNING SCHEMA =================

    # 15. Student Profiles (Detailed Learning Profile for Matching & Personalization)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS student_profiles (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER UNIQUE NOT NULL,
        degree_course TEXT,
        skill_level TEXT DEFAULT 'BEGINNER', -- 'BEGINNER', 'INTERMEDIATE', 'ADVANCED'
        technical_skills_json TEXT DEFAULT '[]',
        interests_json TEXT DEFAULT '[]',
        preferred_subjects_json TEXT DEFAULT '[]',
        career_interest TEXT,
        preferred_language TEXT DEFAULT 'English',
        learning_preference TEXT DEFAULT 'practical', -- 'video', 'text', 'visual', 'interactive', 'practical'
        programming_knowledge_json TEXT DEFAULT '[]',
        goals_text TEXT,
        target_topics_json TEXT DEFAULT '[]',
        onboarding_completed INTEGER DEFAULT 1,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id)
    )
    """)

    # 16. Mentor Profiles
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS mentor_profiles (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER UNIQUE NOT NULL,
        subjects_json TEXT NOT NULL DEFAULT '[]',
        skill_levels_json TEXT NOT NULL DEFAULT '["BEGINNER", "INTERMEDIATE", "ADVANCED"]',
        languages_json TEXT NOT NULL DEFAULT '["English"]',
        capacity INTEGER DEFAULT 10,
        bio TEXT,
        specialization TEXT,
        is_active INTEGER DEFAULT 1,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id)
    )
    """)

    # 17. Mentor Assignments (Active Allocation & Reassignment Audit Trail)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS mentor_assignments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        student_id INTEGER NOT NULL,
        mentor_id INTEGER NOT NULL,
        status TEXT DEFAULT 'ACTIVE', -- 'ACTIVE', 'INACTIVE', 'REASSIGNED'
        match_score REAL DEFAULT 0,
        match_reasons_json TEXT DEFAULT '[]',
        assigned_by TEXT DEFAULT 'AUTO', -- 'AUTO', 'ADMIN'
        assigned_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        ended_at DATETIME,
        FOREIGN KEY (student_id) REFERENCES users(id),
        FOREIGN KEY (mentor_id) REFERENCES users(id)
    )
    """)

    # 18. Mentor Courses (Custom Mentor-Authored Curriculum)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS mentor_courses (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        mentor_id INTEGER NOT NULL,
        title TEXT NOT NULL,
        slug TEXT UNIQUE NOT NULL,
        description TEXT,
        subject TEXT NOT NULL,
        status TEXT DEFAULT 'DRAFT', -- 'DRAFT', 'PUBLISHED'
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (mentor_id) REFERENCES users(id)
    )
    """)

    # 19. Mentor Course Assignments (Mapping Assigned Students to Mentor Courses)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS mentor_course_assignments (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        course_id INTEGER NOT NULL,
        student_id INTEGER NOT NULL,
        assigned_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(course_id, student_id),
        FOREIGN KEY (course_id) REFERENCES mentor_courses(id),
        FOREIGN KEY (student_id) REFERENCES users(id)
    )
    """)

    # 20. Mentor Modules
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS mentor_modules (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        course_id INTEGER NOT NULL,
        title TEXT NOT NULL,
        slug TEXT NOT NULL,
        description TEXT,
        order_index INTEGER DEFAULT 1,
        passing_score INTEGER DEFAULT 70,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(course_id, order_index),
        FOREIGN KEY (course_id) REFERENCES mentor_courses(id)
    )
    """)

    # 21. Mentor Lessons (Topics with Notes, Code Examples, Practice, Quizzes)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS mentor_lessons (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        module_id INTEGER NOT NULL,
        title TEXT NOT NULL,
        slug TEXT NOT NULL,
        topic TEXT NOT NULL,
        notes_md TEXT,
        code_examples_json TEXT DEFAULT '[]',
        practice_exercises_json TEXT DEFAULT '[]',
        downloadable_materials_json TEXT DEFAULT '[]',
        quiz_questions_json TEXT DEFAULT '[]',
        order_index INTEGER DEFAULT 1,
        status TEXT DEFAULT 'DRAFT', -- 'DRAFT', 'PUBLISHED'
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(module_id, order_index),
        FOREIGN KEY (module_id) REFERENCES mentor_modules(id)
    )
    """)

    # 22. Mentor Videos (Validated Uploads with Processing Status)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS mentor_videos (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        lesson_id INTEGER UNIQUE NOT NULL,
        title TEXT NOT NULL,
        description TEXT,
        filename TEXT NOT NULL,
        file_path TEXT NOT NULL,
        file_size_bytes INTEGER NOT NULL,
        mime_type TEXT NOT NULL,
        duration_seconds INTEGER DEFAULT 0,
        thumbnail_url TEXT,
        captions_vtt TEXT,
        language TEXT DEFAULT 'English',
        processing_status TEXT DEFAULT 'uploaded', -- 'uploaded', 'processing', 'ready', 'failed'
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (lesson_id) REFERENCES mentor_lessons(id)
    )
    """)

    # 23. Mentor Lesson Progress (Server-side tracking of watch %, time, quiz score)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS mentor_lesson_progress (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        lesson_id INTEGER NOT NULL,
        completed INTEGER DEFAULT 0,
        watch_pct INTEGER DEFAULT 0,
        time_spent_seconds INTEGER DEFAULT 0,
        last_position_seconds REAL DEFAULT 0,
        quiz_score INTEGER DEFAULT 0,
        practice_completed INTEGER DEFAULT 0,
        updated_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        UNIQUE(user_id, lesson_id),
        FOREIGN KEY (user_id) REFERENCES users(id),
        FOREIGN KEY (lesson_id) REFERENCES mentor_lessons(id)
    )
    """)

    # 24. Mentor Recommendations (Actionable Recovery & Guidance with Stored Reasons)
    cursor.execute("""
    CREATE TABLE IF NOT EXISTS mentor_recommendations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        user_id INTEGER NOT NULL,
        mentor_id INTEGER NOT NULL,
        lesson_id INTEGER,
        recommendation_type TEXT NOT NULL, -- 'REWATCH', 'PREREQ_REVIEW', 'ASK_AI_TUTOR', 'PRACTICE', 'RECOVERY_QUIZ', 'NEXT_LESSON'
        title TEXT NOT NULL,
        reason TEXT NOT NULL,
        action_link TEXT,
        created_at DATETIME DEFAULT CURRENT_TIMESTAMP,
        FOREIGN KEY (user_id) REFERENCES users(id),
        FOREIGN KEY (mentor_id) REFERENCES users(id),
        FOREIGN KEY (lesson_id) REFERENCES mentor_lessons(id)
    )
    """)

    # Seed default Admin and Student users if not present
    cursor.execute("SELECT id FROM users WHERE email = 'admin@dedcode.ai'")
    if not cursor.fetchone():
        admin_pw_hash = hashlib.sha256("admin123".encode()).hexdigest()
        cursor.execute("""
        INSERT INTO users (email, password_hash, name, role, streak_days, auth_provider)
        VALUES ('admin@dedcode.ai', ?, 'DEDCODE Admin', 'ADMIN', 0, 'EMAIL')
        """, (admin_pw_hash,))

    cursor.execute("SELECT id FROM users WHERE email = 'yogesh@dedcode.ai'")
    if not cursor.fetchone():
        student_pw_hash = hashlib.sha256("password123".encode()).hexdigest()
        cursor.execute("""
        INSERT INTO users (email, password_hash, name, role, streak_days, auth_provider)
        VALUES ('yogesh@dedcode.ai', ?, 'Yogesh Kumar', 'STUDENT', 5, 'EMAIL')
        """, (student_pw_hash,))
        y_id = cursor.lastrowid
        cursor.execute("""
        INSERT INTO subscriptions (user_id, plan_name, billing_cycle, price_inr, status)
        VALUES (?, 'Individual Learning', 'Monthly', 499, 'ACTIVE')
        ON CONFLICT(user_id) DO NOTHING
        """, (y_id,))

    # Seed Default Mentors
    mentors_seed = [
        {
            "email": "dr.aravind@dedcode.ai",
            "name": "Dr. Aravind Raman",
            "specialization": "Applied AI & ML Systems",
            "bio": "Former IIT Madras researcher specializing in Machine Learning, Deep Neural Networks, and Python systems.",
            "subjects": ["Python Programming", "Machine Learning", "Data Science", "AI Systems"],
            "skill_levels": ["BEGINNER", "INTERMEDIATE", "ADVANCED"],
            "languages": ["English", "Tamil"],
            "capacity": 15
        },
        {
            "email": "priya.mentor@dedcode.ai",
            "name": "Priya Sundaram",
            "specialization": "Data Analytics & Exploratory Pipelines",
            "bio": "Senior Data Scientist with 8+ years experience in statistical analysis, SQL architectures, and data engineering.",
            "subjects": ["Data Science", "Python Programming", "SQL & Databases", "Data Analytics"],
            "skill_levels": ["BEGINNER", "INTERMEDIATE"],
            "languages": ["English", "Tamil"],
            "capacity": 10
        },
        {
            "email": "rahul.mentor@dedcode.ai",
            "name": "Rahul Sharma",
            "specialization": "Forward Deployed & Cloud Systems",
            "bio": "Principal Systems Engineer specializing in distributed backends, Docker/Kubernetes, and cloud deployment.",
            "subjects": ["Software Engineering", "Cloud Systems", "Backend Systems", "Python Programming"],
            "skill_levels": ["INTERMEDIATE", "ADVANCED"],
            "languages": ["English", "Hindi"],
            "capacity": 10
        }
    ]

    for m in mentors_seed:
        cursor.execute("SELECT id FROM users WHERE email = ?", (m["email"],))
        m_row = cursor.fetchone()
        if not m_row:
            pw_hash = hashlib.sha256("mentor123".encode()).hexdigest()
            cursor.execute("""
            INSERT INTO users (email, password_hash, name, role, streak_days, auth_provider)
            VALUES (?, ?, ?, 'MENTOR', 10, 'EMAIL')
            """, (m["email"], pw_hash, m["name"]))
            m_id = cursor.lastrowid
        else:
            m_id = m_row["id"]
            # Ensure role is MENTOR
            cursor.execute("UPDATE users SET role = 'MENTOR' WHERE id = ?", (m_id,))

        cursor.execute("SELECT id FROM mentor_profiles WHERE user_id = ?", (m_id,))
        if not cursor.fetchone():
            import json
            cursor.execute("""
            INSERT INTO mentor_profiles (user_id, subjects_json, skill_levels_json, languages_json, capacity, bio, specialization, is_active)
            VALUES (?, ?, ?, ?, ?, ?, ?, 1)
            """, (
                m_id,
                json.dumps(m["subjects"]),
                json.dumps(m["skill_levels"]),
                json.dumps(m["languages"]),
                m["capacity"],
                m["bio"],
                m["specialization"]
            ))

    conn.commit()
    conn.close()

if __name__ == "__main__":
    init_db()
    print("Database initialized with strict relational constraints and subscriptions table.")
