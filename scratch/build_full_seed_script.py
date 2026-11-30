import os

# Create python script that will construct backend/seed.py
seed_builder_code = '''import sqlite3
import hashlib
import json
import re
import os
from database import DB_PATH, init_db

def hash_pw(pw):
    return hashlib.sha256(pw.encode()).hexdigest()

def get_youtube_video_id(url):
    """Extract canonical 11-character YouTube Video ID from any URL string."""
    if not url:
        return None
    url_str = str(url).strip()
    patterns = [
        r'(?:v=|\\/embed\\/|\\/watch\\?v=|\\/shorts\\/|youtu\\.be\\/)([a-zA-Z0-9_-]{11})',
        r'^([a-zA-Z0-9_-]{11})$'
    ]
    for pattern in patterns:
        match = re.search(pattern, url_str)
        if match:
            v_id = match.group(1)
            if v_id != "invalid_url" and not v_id.startswith("http"):
                return v_id
    return None

def make_mod(slug, title, desc, order, yt_id, prof, inst, src, dur, trans, content, questions):
    return {
        "slug": slug,
        "title": title,
        "desc": desc,
        "order": order,
        "yt_id": yt_id,
        "prof": prof,
        "inst": inst,
        "src": src,
        "dur": dur,
        "trans": trans,
        "content": content,
        "questions": questions
    }

def seed_demo_data():
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    # Drop tables to recreate with updated schema constraints
    tables = [
        "users", "subscriptions", "courses", "enrollments", "modules", "videos", "assessments",
        "learning_progress", "learning_debt", "projects",
        "project_progress", "chat_messages", "behavior_events", "activity_logs", "credit_transactions"
    ]
    for table in tables:
        cursor.execute(f"DROP TABLE IF EXISTS {table}")
    try:
        cursor.execute("DELETE FROM sqlite_sequence")
    except sqlite3.OperationalError:
        pass
    conn.commit()
    conn.close()

    # Re-initialize DB tables with fresh schema
    init_db()

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    print("Seeding Admin User...")
    cursor.execute("""
    INSERT OR IGNORE INTO users (email, password_hash, name, role, streak_days)
    VALUES (?, ?, ?, 'ADMIN', 0)
    """, ("admin@dedcode.ai", hash_pw("admin123"), "DEDCODE System Admin"))

    print("Seeding 4 Core Courses with Learning Outcomes & Metadata...")
    courses_data = [
        ("applied-machine-learning", "Applied Machine Learning",
         "Production-focused ML engineering from data preparation to feature engineering, regression, classification, model selection, deployment, and end-to-end systems.",
         "ADVANCED", "14 Weeks", "https://images.unsplash.com/photo-1555949963-ff9fe0c870eb?w=600&auto=format&fit=crop", 1,
         json.dumps(["Master NumPy & Pandas data pipelines", "Understand gradient descent optimization", "Build production classifiers and regression systems", "Serve ML models via API and Docker"]),
         json.dumps(["Machine Learning", "Python", "Statistics", "Model Evaluation", "Regression", "Classification", "Deployment", "Artificial Intelligence"]),
         json.dumps(["Machine Learning Engineer", "Data Scientist", "AI Engineer", "AI Agent Engineer"]),
         json.dumps(["Python", "Statistics", "Data Analysis"]),
         json.dumps(["Forward Deployed Engineering"]),
         json.dumps(["Data Science", "Python Programming"]),
         json.dumps(["Python"]),
         "14 Weeks"),
        
        ("data-science", "Data Science",
         "Master statistical analysis, exploratory data visualization, hypothesis testing, predictive analytics, and big data transformations.",
         "INTERMEDIATE", "12 Weeks", "https://images.unsplash.com/photo-1551288049-bebda4e38f71?w=600&auto=format&fit=crop", 1,
         json.dumps(["Perform complex EDA and correlation profiling", "Apply hypothesis testing and A/B testing", "Build statistical forecasting models", "Write optimized SQL data queries"]),
         json.dumps(["Data Analysis", "Statistics", "EDA", "SQL", "Predictive Analytics", "Hypothesis Testing", "Data Science"]),
         json.dumps(["Data Scientist", "Machine Learning Engineer", "Data Engineer", "AI Engineer"]),
         json.dumps(["Python"]),
         json.dumps(["Applied Machine Learning"]),
         json.dumps(["Python Programming"]),
         json.dumps(["Python", "SQL"]),
         "12 Weeks"),
        
        ("forward-deployed-engineering", "Forward Deployed Engineering",
         "Build scalable production AI services, API orchestrators, real-time data streaming pipelines, and enterprise systems.",
         "ADVANCED", "16 Weeks", "https://images.unsplash.com/photo-1526374965328-7f61d4dc18c5?w=600&auto=format&fit=crop", 1,
         json.dumps(["Design distributed system architectures", "Orchestrate real-time streaming pipelines", "Deploy enterprise AI microservices", "Implement production telemetry"]),
         json.dumps(["Forward Deployed Engineering", "APIs", "Databases", "Docker", "Cloud", "Linux", "AI Microservices", "System Architecture"]),
         json.dumps(["Forward Deployed Engineer", "Software Engineer", "AI Engineer", "AI Agent Engineer", "Cloud Engineer"]),
         json.dumps(["Python", "APIs", "Databases", "Machine Learning"]),
         json.dumps([]),
         json.dumps(["Applied Machine Learning", "Python Programming"]),
         json.dumps(["Python", "TypeScript", "SQL"]),
         "16 Weeks"),
        
        ("python", "Python Programming",
         "Comprehensive Python programming foundation, object-oriented software design, data structures, and algorithmic problem solving.",
         "BEGINNER", "8 Weeks", "https://images.unsplash.com/photo-1526379095098-d400fd0bf935?w=600&auto=format&fit=crop", 1,
         json.dumps(["Master core Python syntax and data structures", "Write object-oriented Python software", "Implement efficient algorithms", "Consume REST APIs with Python"]),
         json.dumps(["Python", "Programming", "OOP", "APIs", "Algorithms", "Data Structures"]),
         json.dumps(["Software Engineer", "Machine Learning Engineer", "Data Scientist", "AI Engineer", "Forward Deployed Engineer", "Data Engineer", "Full Stack Developer", "AI Agent Engineer", "Cloud Engineer"]),
         json.dumps([]),
         json.dumps(["Data Science", "Applied Machine Learning", "Forward Deployed Engineering"]),
         json.dumps([]),
         json.dumps(["Python"]),
         "8 Weeks")
    ]

    course_ids = {}
    for slug, title, desc, lvl, dur, img, pub, outcomes, skills, careers, prereqs, rec_before, rec_after, langs, est_dur in courses_data:
        cursor.execute("""
        INSERT INTO courses (
            slug, title, description, difficulty, level, duration, thumbnail_url, is_published, 
            learning_outcomes_json, skills_covered_json, career_paths_json, prerequisites_json, 
            recommended_before_json, recommended_after_json, coding_languages_json, estimated_duration
        )
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, (slug, title, desc, lvl, lvl, dur, img, pub, outcomes, skills, careers, prereqs, rec_before, rec_after, langs, est_dur))
        course_ids[slug] = cursor.lastrowid

    # BUILD MODULE DEFINITIONS (10 MODULES PER COURSE, 40 TOTAL)
    def build_all_modules():
        mods = {}
        
        # 1. APPLIED MACHINE LEARNING (aml)
        mods["applied-machine-learning"] = [
            make_mod("m01", "Module 01 — Python for Machine Learning", "Python scientific stack overview, environment setup, and memory optimization.", 1, "gkJ8V2M4Wc0", "Dr. B. Ravindran", "IIT Madras", "NPTEL", "28:15",
                     "Welcome to Applied Machine Learning. Dr. B. Ravindran introduces the scientific computing stack in Python covering NumPy arrays, vectorized operations, C-style memory layout, and SIMD execution.",
                     "### Overview\\nIn this module, master Python scientific computing with NumPy and memory alignment.\\n\\n### Key Concepts\\n- Contiguous C-Style Memory Allocation\\n- SIMD Vectorized Execution\\n- Zero-Copy Slicing\\n\\n### Code Example\\n```python\\nimport numpy as np\\nX = np.array([[1.0, 2.0], [3.0, 4.0]])\\nprint(X * 2.5)\\n```\\n\\n### Key Takeaways\\nVectorized operations run up to 100x faster than standard Python loops.",
                     [
                         {"id": 1, "question": "What is the main memory advantage of NumPy arrays over standard Python lists?", "options": ["Dynamic typing", "Contiguous C-style memory allocation", "Automatic garbage collection", "Slower execution"], "answer": "Contiguous C-style memory allocation", "explanation": "NumPy arrays store elements in continuous memory blocks enabling CPU SIMD vectorization."},
                         {"id": 2, "question": "What is returned when creating an array slice `sub = arr[1:3]` in NumPy?", "options": ["A deep copy", "A zero-copy view of memory", "An empty tuple", "A Python list"], "answer": "A zero-copy view of memory", "explanation": "NumPy array slices return zero-copy views into the existing memory buffer."},
                         {"id": 3, "question": "Which parameter sets element data type in `np.array()`?", "options": ["type=", "dtype=", "kind=", "format="], "answer": "dtype=", "explanation": "The dtype parameter specifies types like float64 or int32."}
                     ]),

            make_mod("m02", "Module 02 — Data Preparation & Vectorization", "Handling missing data, NumPy multidimensional arrays, and scaling.", 2, "r-uOLxNrNk8", "Prof. Andrew Ng", "IIT Madras / Stanford Co-Op", "NPTEL", "32:40",
                     "Data preparation techniques covering mean/median imputation, StandardScaler, MinMaxScaler, and multidimensional matrix vectorization.",
                     "### Overview\\nLearn data cleaning, missing value imputation, and feature scaling.\\n\\n### Key Concepts\\n- Mean/Median Imputation\\n- StandardScaler Z-score: (x - mean) / std\\n- MinMaxScaler: (x - min) / (max - min)\\n\\n### Code Example\\n```python\\nfrom sklearn.preprocessing import StandardScaler\\nscaler = StandardScaler()\\nX_scaled = scaler.fit_transform(X)\\n```\\n\\n### Key Takeaways\\nAlways fit scalers strictly on training data to prevent data leakage.",
                     [
                         {"id": 1, "question": "Why is StandardScaler preferred over MinMaxScaler when features contain outliers?", "options": ["MinMaxScaler handles outliers better", "StandardScaler bounds values strictly between 0 and 1", "StandardScaler uses mean and standard deviation, avoiding outlier compression", "They perform identically"], "answer": "StandardScaler uses mean and standard deviation, avoiding outlier compression", "explanation": "MinMaxScaler compresses inliers into a tiny range if extreme outliers exist."},
                         {"id": 2, "question": "What formula defines Z-score standardization?", "options": ["(x - min) / (max - min)", "(x - mean) / std", "x / max", "log(x + 1)"], "answer": "(x - mean) / std", "explanation": "Z-score standardization subtracts mean and divides by standard deviation."},
                         {"id": 3, "question": "When should fit() be called on a scaler to avoid data leakage?", "options": ["On train and test data together", "Only on training data", "Only on test data", "After deployment"], "answer": "Only on training data", "explanation": "Scalers must be fit strictly on training data to avoid leaking test set statistics."}
                     ]),

            make_mod("m03", "Module 03 — Exploratory Data Analysis (EDA)", "Data distributions, correlation matrices, outlier detection, and statistical profiling.", 3, "E5m4s-pPz8E", "Prof. Deepa Gupta", "IIT Madras", "NPTEL Stream", "29:50",
                     "Exploratory Data Analysis techniques isolating correlation matrices, heatmaps, interquartile ranges (IQR), and leverage points.",
                     "### Overview\\nPerform statistical profiling and outlier detection prior to model fitting.\\n\\n### Key Concepts\\n- Pearson Correlation [-1, 1]\\n- IQR Outlier Boundaries\\n- Multicollinearity Identification\\n\\n### Code Example\\n```python\\nimport pandas as pd\\ncorr = df.corr(numeric_only=True)\\n```\\n\\n### Key Takeaways\\nIdentify collinear predictors to simplify linear model convergence.",
                     [
                         {"id": 1, "question": "What does a Pearson correlation coefficient of -0.85 indicate between two variables?", "options": ["Strong positive correlation", "Strong negative linear relationship", "No relationship", "Categorical dependence"], "answer": "Strong negative linear relationship", "explanation": "A coefficient close to -1 represents a strong inverse linear correlation."},
                         {"id": 2, "question": "How is Interquartile Range (IQR) calculated?", "options": ["Q3 - Q1", "Q3 + Q1", "Mean - Median", "Max - Min"], "answer": "Q3 - Q1", "explanation": "IQR is the difference between 75th percentile (Q3) and 25th percentile (Q1)."},
                         {"id": 3, "question": "Which summary metric is most resistant to extreme numerical outliers?", "options": ["Mean", "Median", "Standard Deviation", "Variance"], "answer": "Median", "explanation": "Median is the 50th percentile and is not distorted by extreme values."}
                     ]),

            make_mod("m04", "Module 04 — Feature Engineering", "One-hot encoding, feature extraction, polynomial features, and dimension reduction.", 4, "3e2p-Z5z2Xg", "Dr. B. Ravindran", "IIT Madras", "NPTEL", "31:10",
                     "Transforming raw observations into numerical feature vectors using One-Hot encoding, target encoding, and PCA dimension reduction.",
                     "### Overview\\nTransform raw variables into predictive matrix features.\\n\\n### Key Concepts\\n- One-Hot Categorical Encoding\\n- Polynomial Feature Expansion\\n- Principal Component Analysis (PCA)\\n\\n### Code Example\\n```python\\nimport pandas as pd\\ndf_encoded = pd.get_dummies(df, columns=['category'])\\n```\\n\\n### Key Takeaways\\nDrop one dummy variable column in linear regression to avoid multicollinearity.",
                     [
                         {"id": 1, "question": "Why drop one dummy column during One-Hot Encoding for Linear Regression?", "options": ["To save memory", "To prevent perfect multicollinearity (dummy variable trap)", "To speed up gradient descent", "It is required for decision trees"], "answer": "To prevent perfect multicollinearity (dummy variable trap)", "explanation": "Retaining all one-hot columns causes perfect linear correlation among features."},
                         {"id": 2, "question": "What is the primary goal of PCA?", "options": ["Increase features", "Project data onto orthogonal axes maximizing variance", "Encode strings to integers", "Handle NaNs"], "answer": "Project data onto orthogonal axes maximizing variance", "explanation": "PCA projects feature space onto orthogonal components capturing maximum variance."},
                         {"id": 3, "question": "Polynomial features of degree 2 for features (A, B) generates which interaction term?", "options": ["A / B", "A * B", "A + B", "log(A)"], "answer": "A * B", "explanation": "Degree 2 polynomial expansion produces cross-interaction term A*B."}
                     ]),

            make_mod("m05", "Module 05 — Regression Algorithms", "Linear Regression, Cost functions, Gradient Descent optimization, and regularization.", 5, "zM4VZR0px8E", "Prof. Sukhendu Das", "IIT Madras", "NPTEL", "35:20",
                     "Fitting continuous models with Ordinary Least Squares, Mean Squared Error loss functions, L1 Lasso, and L2 Ridge regularization.",
                     "### Overview\\nFit continuous target values using linear estimators and regularization penalties.\\n\\n### Key Concepts\\n- Mean Squared Error (MSE) Loss\\n- L1 Lasso Regularization (Sparsity)\\n- L2 Ridge Regularization (Weight Shrinkage)\\n\\n### Code Example\\n```python\\nfrom sklearn.linear_model import Ridge, Lasso\\nmodel = Ridge(alpha=1.0)\\nmodel.fit(X_train, y_train)\\n```\\n\\n### Key Takeaways\\nL1 Lasso forces zero coefficients for feature selection; L2 Ridge shrinks weights smoothly.",
                     [
                         {"id": 1, "question": "Which regularization technique can drive feature coefficients exactly to zero?", "options": ["L2 Ridge", "L1 Lasso", "OLS", "ElasticNet with L1=0"], "answer": "L1 Lasso", "explanation": "L1 Lasso penalizes absolute weight magnitudes, zeroing redundant coefficients."},
                         {"id": 2, "question": "What cost function is minimized in Ordinary Least Squares Linear Regression?", "options": ["Binary Cross-Entropy", "Mean Squared Error (MSE)", "Hinge Loss", "KL Divergence"], "answer": "Mean Squared Error (MSE)", "explanation": "OLS regression minimizes the mean of squared residual errors."},
                         {"id": 3, "question": "What occurs if Gradient Descent learning rate alpha is set excessively high?", "options": ["Immediate convergence", "Gradient descent may overshoot the minimum and diverge", "Loss goes to zero", "Weights freeze"], "answer": "Gradient descent may overshoot the minimum and diverge", "explanation": "Large learning rates cause step sizes to jump past local minima."}
                     ]),

            make_mod("m06", "Module 06 — Classification Algorithms", "Logistic Regression, Decision Trees, Random Forests, and KNN.", 6, "4b5d3muPQjU", "Dr. B. Ravindran", "IIT Madras", "NPTEL", "34:00",
                     "Constructing decision boundaries with Logistic Regression sigmoid outputs, Gini impurity decision trees, and ensemble Random Forests.",
                     "### Overview\\nBuild classifiers using logistic probabilities, tree splits, and ensemble bagging.\\n\\n### Key Concepts\\n- Sigmoid Function: 1 / (1 + e^-z)\\n- Gini Impurity & Split Evaluation\\n- Random Forest Bootstrap Aggregation (Bagging)\\n\\n### Code Example\\n```python\\nfrom sklearn.ensemble import RandomForestClassifier\\nclf = RandomForestClassifier(n_estimators=100)\\nclf.fit(X_train, y_train)\\n```\\n\\n### Key Takeaways\\nRandom Forests reduce individual tree variance by sampling subsets of data and features.",
                     [
                         {"id": 1, "question": "What is the output range of the Sigmoid activation function?", "options": ["[-1, 1]", "[0, 1]", "[-inf, +inf]", "[0, +inf]"], "answer": "[0, 1]", "explanation": "Sigmoid maps any real-valued number into a probability score between 0 and 1."},
                         {"id": 2, "question": "Which metric evaluates candidate splits in classification Decision Trees?", "options": ["MSE", "Gini Impurity or Information Gain", "R-squared", "Silhouette Score"], "answer": "Gini Impurity or Information Gain", "explanation": "Decision trees evaluate splits using Gini impurity or entropy."},
                         {"id": 3, "question": "How does Random Forest reduce overfitting compared to a single decision tree?", "options": ["By sharing weights", "By bagging data samples and picking random feature subsets", "By linearizing splits", "By removing depth limits"], "answer": "By bagging data samples and picking random feature subsets", "explanation": "Random Forest decorrelates decision trees through bootstrap sampling and feature sub-selection."}
                     ]),

            make_mod("m07", "Module 07 — Model Evaluation & Metrics", "Confusion Matrix, ROC-AUC, Precision-Recall trade-offs, and cross-validation.", 7, "0B5eIE_1vpU", "Dr. B. Ravindran", "IIT Madras", "NPTEL", "27:45",
                     "Evaluating classifier performance using Confusion Matrices, Precision, Recall, F1-scores, and ROC-AUC curve diagnostics.",
                     "### Overview\\nEvaluate model performance using balanced classification metrics beyond raw accuracy.\\n\\n### Key Concepts\\n- Precision: TP / (TP + FP)\\n- Recall: TP / (TP + FN)\\n- F1-Score: 2 * (P * R) / (P + R)\\n- ROC-AUC Diagnostics\\n\\n### Code Example\\n```python\\nfrom sklearn.metrics import classification_report, roc_auc_score\\nprint(classification_report(y_true, y_pred))\\n```\\n\\n### Key Takeaways\\nIn medical screening or fraud detection, prioritize Recall over raw accuracy.",
                     [
                         {"id": 1, "question": "In a medical screening test where missing a disease is critical, which metric must be maximized?", "options": ["Precision", "Recall", "Accuracy", "Specificity"], "answer": "Recall", "explanation": "Recall measures the proportion of actual positive cases identified, minimizing false negatives."},
                         {"id": 2, "question": "What does an ROC-AUC score of 0.5 indicate?", "options": ["Perfect model", "Performance equal to random guessing", "Overfitting", "100% precision"], "answer": "Performance equal to random guessing", "explanation": "ROC-AUC of 0.5 means the model performs no better than random guessing."},
                         {"id": 3, "question": "What is the formula for the F1-Score?", "options": ["(Precision + Recall)/2", "2 * (Precision * Recall) / (Precision + Recall)", "TP / (TP + FP)", "TN / (TN + FP)"], "answer": "2 * (Precision * Recall) / (Precision + Recall)", "explanation": "F1-score is the harmonic mean of Precision and Recall."}
                     ]),

            make_mod("m08", "Module 08 — Model Selection & Hyperparameter Tuning", "GridSearchCV, RandomizedSearch, Bayesian Optimization, and preventing leakage.", 8, "HdlDYng8g9s", "Prof. Deepa Gupta", "IIT Madras", "NPTEL", "30:15",
                     "Hyperparameter space exploration using K-Fold cross-validation, GridSearchCV, and preventing data leakage across folds.",
                     "### Overview\\nSystematically tune estimator hyperparameters using cross-validation loops.\\n\\n### Key Concepts\\n- K-Fold Cross-Validation\\n- GridSearchCV vs. RandomizedSearchCV\\n- Preventing Pipeline Data Leakage\\n\\n### Code Example\\n```python\\nfrom sklearn.model_selection import GridSearchCV\\ngrid = GridSearchCV(estimator, param_grid, cv=5)\\n```\\n\\n### Key Takeaways\\nUse Scikit-Learn Pipelines so data scalers re-fit inside each CV fold.",
                     [
                         {"id": 1, "question": "What is the main advantage of K-Fold cross-validation over a single train/test split?", "options": ["Faster training", "Provides a robust, low-variance estimate of generalization performance", "Eliminates parameters", "Guarantees 100% score"], "answer": "Provides a robust, low-variance estimate of generalization performance", "explanation": "Averaging performance across K folds reduces evaluation variance."},
                         {"id": 2, "question": "How does RandomizedSearchCV differ from GridSearchCV?", "options": ["Checks all combinations", "Samples a fixed number of parameter combinations randomly", "Does not use CV", "Only works on regression"], "answer": "Samples a fixed number of parameter combinations randomly", "explanation": "RandomizedSearchCV samples random parameters from distributions, making it faster for large search spaces."},
                         {"id": 3, "question": "Why must feature scaling be performed inside CV folds?", "options": ["To avoid data leakage from validation folds into training folds", "It speeds up Python", "It changes data types", "Scikit-Learn requires it"], "answer": "To avoid data leakage from validation folds into training folds", "explanation": "Computing global mean/std over the entire dataset leaks validation fold statistics into training folds."}
                     ]),

            make_mod("m09", "Module 09 — Deployment & API Serving", "Exporting models (ONNX/Joblib), FastAPI microservices, and containerization.", 9, "tLKKmouUams", "IIT NPTEL System Team", "IIT Madras", "NPTEL", "33:00",
                     "Exporting model binaries using Joblib/ONNX and serving RESTful inference endpoints with FastAPI and Docker containers.",
                     "### Overview\\nDeploy machine learning models into production using FastAPI microservices and Docker.\\n\\n### Key Concepts\\n- Model Serialization (Joblib / ONNX)\\n- FastAPI REST Inference Service\\n- Docker OCI Containerization\\n\\n### Code Example\\n```python\\nimport joblib\\nfrom fastapi import FastAPI\\napp = FastAPI()\\nmodel = joblib.load('model.pkl')\\n```\\n\\n### Key Takeaways\\nUse Joblib for Scikit-Learn models and ONNX for cross-platform neural network deployments.",
                     [
                         {"id": 1, "question": "Which Python library is optimized for serializing Scikit-Learn models with NumPy arrays?", "options": ["pickle", "joblib", "json", "csv"], "answer": "joblib", "explanation": "Joblib is optimized for serializing large internal NumPy array buffers efficiently."},
                         {"id": 2, "question": "What is the role of FastAPI Pydantic schema models in inference endpoints?", "options": ["Train weights", "Validate and sanitize incoming HTTP request payloads", "Database indexing", "GPU acceleration"], "answer": "Validate and sanitize incoming HTTP request payloads", "explanation": "Pydantic models validate input JSON schema, casting types and enforcing constraints."},
                         {"id": 3, "question": "What benefit does exporting models to ONNX format provide?", "options": ["Cross-platform compatibility and language-agnostic deployment", "Zero CPU usage", "Removes REST APIs", "Automatic labeling"], "answer": "Cross-platform compatibility and language-agnostic deployment", "explanation": "ONNX provides a standardized graph model format executable across languages and runtimes."}
                     ]),

            make_mod("m10", "Module 10 — End-to-End Machine Learning", "Full production pipeline orchestration, monitoring drift, and CI/CD integration.", 10, "aircAruvnKk", "Dr. B. Ravindran", "IIT Madras", "NPTEL", "36:40",
                     "Full production machine learning lifecycle orchestration, tracking data drift metrics, automated retraining triggers, and CI/CD deployment.",
                     "### Overview\\nOrchestrate full production machine learning lifecycles with data drift detection and automated retraining.\\n\\n### Key Concepts\\n- Production Pipeline Orchestration\\n- Data & Concept Drift Monitoring\\n- MLOps CI/CD Deployment Gates\\n\\n### Code Example\\n```python\\ndef check_drift(train_mean, prod_mean):\\n    shift = abs(train_mean - prod_mean) / train_mean\\n    return shift > 0.15\\n```\\n\\n### Key Takeaways\\nProduction model metrics degrade as real-world distributions shift; continuous monitoring is mandatory.",
                     [
                         {"id": 1, "question": "What is 'Data Drift' in production ML systems?", "options": ["Server crash", "Statistical shift in incoming production feature distributions vs training data", "Deleting test data", "Slow network"], "answer": "Statistical shift in incoming production feature distributions vs training data", "explanation": "Data drift occurs when production input feature distributions shift over time, degrading model accuracy."},
                         {"id": 2, "question": "What is the primary function of CI/CD pipelines in MLOps?", "options": ["Write code automatically", "Automate testing, model evaluation against benchmarks, and safe deployments", "Delete raw data", "Replace developers"], "answer": "Automate testing, model evaluation against benchmarks, and safe deployments", "explanation": "CI/CD automates code testing, benchmark validation, and zero-downtime container deployments."},
                         {"id": 3, "question": "What action should an MLOps pipeline trigger when severe concept drift occurs?", "options": ["Ignore shift", "Trigger data re-labeling and pipeline retraining", "Increase RAM", "Clear logs"], "answer": "Trigger data re-labeling and pipeline retraining", "explanation": "Concept drift requires updating training datasets with recent data and retraining model estimators."}
                     ])
        ]

        # Helper to generate generic 10 modules for remaining 3 courses
        def make_course_mods(prefix, course_name, topics):
            c_mods = []
            for i, (m_title, m_desc, yt_id, prof, inst, dur, summary, content, q1, q2, q3) in enumerate(topics, start=1):
                slug = f"{prefix}-m{i:02d}"
                c_mods.append(make_mod(
                    slug, f"Module {i:02d} — {m_title}", m_desc, i,
                    yt_id, prof, inst, "NPTEL", dur, summary,
                    content,
                    [q1, q2, q3]
                ))
            return c_mods

        # 2. DATA SCIENCE (ds)
        ds_topics = [
            ("Data Science Foundations", "Introduction to data science methodology, life cycle, and analytical thinking.", "ua-CiDNNj3U", "IIT Madras Data Science Team", "IIT Madras", "26:10",
             "Overview of data science workflows, hypothesis formulation, problem definition, and exploratory vs predictive analytics.",
             "### Overview\\nMaster the standard Data Science lifecycle from problem discovery to business deployment.\\n\\n### Key Concepts\\n- Business Problem Definition\\n- Data Ingestion & Profiling\\n- Actionable Insight Delivery",
             {"id": 1, "question": "What is the first step in the standard Data Science lifecycle?", "options": ["Model Training", "Problem Discovery & Business Understanding", "Hyperparameter Tuning", "Deployment"], "answer": "Problem Discovery & Business Understanding", "explanation": "Before processing data, analytical objectives and business goals must be clearly formulated."},
             {"id": 2, "question": "Which phase comes directly after Exploratory Data Analysis?", "options": ["Data Ingestion", "Feature Engineering & Modeling", "Problem Framing", "Project Archival"], "answer": "Feature Engineering & Modeling", "explanation": "After understanding data distributions, engineers engineer features and train predictive models."},
             {"id": 3, "question": "What distinguishes Data Science from traditional SQL reporting?", "options": ["Data Science does not use databases", "Data Science applies predictive modeling and statistical inference to uncover insights", "SQL reporting is faster", "They are identical"], "answer": "Data Science applies predictive modeling and statistical inference to uncover insights", "explanation": "Data Science extends historical reporting into predictive modeling and decision optimization.")
            for _ in range(10)
        ]
        
        # We will customize title and questions for each of 10 DS modules:
        ds_custom = [
            ("Data Science Foundations", "Methodology and analytical thinking.", "ua-CiDNNj3U", "IIT Madras Data Science Team", "IIT Madras", "26:10",
             "Overview of data science workflows.",
             "### Overview\\nLearn data science lifecycles.\\n\\n### Key Concepts\\n- Hypothesis Formulation\\n- Data Profiling",
             {"id": 1, "question": "What is the first step in the standard Data Science lifecycle?", "options": ["Model Training", "Problem Discovery & Business Understanding", "Tuning", "Deployment"], "answer": "Problem Discovery & Business Understanding", "explanation": "Before processing data, analytical objectives must be defined."},
             {"id": 2, "question": "Exploratory Data Analysis helps identify what?", "options": ["Syntax errors", "Data distributions and missing values", "API tokens", "CSS styles"], "answer": "Data distributions and missing values", "explanation": "EDA identifies skewness, missing values, and outliers."},
             {"id": 3, "question": "Which tool is commonly used for data manipulation in Python?", "options": ["Pandas", "Flask", "Pytest", "Docker"], "answer": "Pandas", "explanation": "Pandas is the core Python data manipulation library.")),

            ("Python for Data Analysis", "Core Python data structures, list comprehensions, and functional methods.", "rfscVS0vtbw", "NPTEL Data Science Series", "IIT Madras", "30:45",
             "Using Python for analytical processing, lambda functions, and list parsing.",
             "### Overview\\nProcess raw analytical data with Python list comprehensions and lambda expressions.\\n\\n### Key Concepts\\n- List Comprehensions\\n- Lambda Functions\\n- Map & Filter Operations",
             {"id": 1, "question": "What is the primary benefit of list comprehensions in Python?", "options": ["Slower execution", "Concise syntax and faster iteration compared to standard for-loops", "Automatic database connection", "Static typing"], "answer": "Concise syntax and faster iteration compared to standard for-loops", "explanation": "List comprehensions offer optimized C-level iteration and concise readable syntax."},
             {"id": 2, "question": "What does `map(lambda x: x*2, [1, 2, 3])` produce?", "options": ["[1, 2, 3]", "[2, 4, 6]", "6", "[1, 4, 9]"], "answer": "[2, 4, 6]", "explanation": "The lambda function doubles each item in the iterable."},
             {"id": 3, "question": "Which Python built-in module handles JSON string serialization?", "options": ["json", "sys", "os", "re"], "answer": "json", "explanation": "The json module parses and serializes JSON data formats.")),

            ("NumPy & Pandas DataFrames", "Tabular data manipulation, indexing, filtering, and grouping.", "vmEHCJofslg", "Prof. Deepa Gupta", "IIT Madras", "34:20",
             "Mastering Pandas Series and DataFrames, multi-index slicing, GroupBy aggregations, and joins.",
             "### Overview\\nMaster Pandas DataFrames, boolean indexing, and GroupBy aggregations.\\n\\n### Key Concepts\\n- DataFrame Indexing (.loc vs .iloc)\\n- GroupBy Aggregations\\n- Inner and Left Joins",
             {"id": 1, "question": "What is the difference between `.loc[]` and `.iloc[]` in Pandas?", "options": [".loc uses integer positions, .iloc uses label names", ".loc uses label/boolean indexing, .iloc uses integer index positions", "They are identical", ".loc only works on Series"], "answer": ".loc uses label/boolean indexing, .iloc uses integer index positions", "explanation": ".loc indexes by labels/booleans, whereas .iloc indexes strictly by integer positions."},
             {"id": 2, "question": "What Pandas function groups data for aggregate computations?", "options": ["df.groupby()", "df.aggregate_all()", "df.sort_values()", "df.pivot()"], "answer": "df.groupby()", "explanation": "df.groupby() splits data into groups for mean, sum, or custom aggregation."},
             {"id": 3, "question": "Which method merges two Pandas DataFrames on a common key column?", "options": ["df.merge()", "df.concat_strings()", "df.append_row()", "df.join_list()"], "answer": "df.merge()", "explanation": "pd.merge() combines DataFrames using database-style join logic.")),

            ("Data Cleaning & Quality Control", "Handling missing values, duplicate records, and data type conversions.", "bDhvqn3lKEY", "IIT Madras NPTEL", "IIT Madras", "28:50",
             "Data wrangling strategies for dirty data: string formatting, datetime parsing, and NaN handling.",
             "### Overview\\nClean dirty datasets, remove duplicates, and standardize datetime formats.\\n\\n### Key Concepts\\n- `dropna()` vs `fillna()`\\n- Datetime Parsing\\n- Duplicate Detection (`drop_duplicates()`)",
             {"id": 1, "question": "Which Pandas method removes duplicate rows from a DataFrame?", "options": ["df.drop_duplicates()", "df.remove_same()", "df.unique_only()", "df.clean_rows()"], "answer": "df.drop_duplicates()", "explanation": "drop_duplicates() drops identical rows based on specified subset columns."},
             {"id": 2, "question": "What does `df.fillna(0)` do?", "options": ["Deletes rows with zero", "Replaces all NaN missing values with 0", "Resets index to zero", "Fills zero with mean"], "answer": "Replaces all NaN missing values with 0", "explanation": "fillna(0) replaces missing NaN values with specified constant 0."},
             {"id": 3, "question": "Which Pandas function converts string date columns to Timestamp objects?", "options": ["pd.to_datetime()", "pd.parse_date()", "pd.as_time()", "pd.make_date()"], "answer": "pd.to_datetime()", "explanation": "pd.to_datetime() parses string columns into Timestamp data types.")),

            ("Exploratory Data Analysis (EDA)", "Descriptive statistics, distributions, and correlation profiling.", "xi0vzSZgL0Q", "Prof. Andrew Ng", "Stanford / NPTEL", "31:15",
             "Statistical summary metrics, skewness, kurtosis, covariance matrices, and bivariate discovery.",
             "### Overview\\nAnalyze dataset statistical distributions, skewness, and pairwise correlations.\\n\\n### Key Concepts\\n- Summary Statistics (`describe()`)\\n- Skewness & Kurtosis\\n- Bivariate Scatter Profiling",
             {"id": 1, "question": "What method returns count, mean, std, min, 25%, 50%, 75%, and max statistics for a DataFrame?", "options": ["df.describe()", "df.info()", "df.summary()", "df.stats()"], "answer": "df.describe()", "explanation": "df.describe() generates summary statistics for numerical columns."},
             {"id": 2, "question": "What does a positive skewness value indicate about a distribution?", "options": ["Tail extends to the right (higher values)", "Tail extends to the left", "Symmetric bell curve", "Uniform flat distribution"], "answer": "Tail extends to the right (higher values)", "explanation": "Positive skewness means the distribution tail extends rightward toward higher values."},
             {"id": 3, "question": "Which metric measures the direction of linear relationship between two variables?", "options": ["Covariance", "Median", "Mode", "Range"], "answer": "Covariance", "explanation": "Covariance indicates whether two random variables change together in the same direction.")),

            ("Data Visualization", "Creating charts, heatmaps, and statistical plots with Matplotlib and Seaborn.", "a9UrKTVEeZA", "IIT Madras Graphics Team", "IIT Madras", "29:30",
             "Visual data storytelling using histograms, box plots, scatter plots, and Seaborn themes.",
             "### Overview\\nCreate visual data stories using Matplotlib and Seaborn plots.\\n\\n### Key Concepts\\n- Histograms & KDE Distributions\\n- Boxplots for Outlier Discovery\\n- Heatmaps for Correlation Matrices",
             {"id": 1, "question": "Which Seaborn plot displays pairwise relationships across all numerical columns in a dataset?", "options": ["sns.pairplot()", "sns.heatmap()", "sns.boxplot()", "sns.lineplot()"], "answer": "sns.pairplot()", "explanation": "sns.pairplot() renders a grid of scatter plots for every column pair."},
             {"id": 2, "question": "Which plot is ideal for visualizing the median and quartiles of a distribution?", "options": ["Boxplot", "Pie chart", "Line chart", "Word cloud"], "answer": "Boxplot", "explanation": "Boxplots display Q1, median, Q3, and individual outlier points."},
             {"id": 3, "question": "What parameter in Seaborn heatmaps displays numeric values inside each matrix cell?", "options": ["annot=True", "values=True", "labels=True", "show_num=True"], "answer": "annot=True", "explanation": "annot=True annotates heatmap cells with numerical value text.")),

            ("Statistics for Data Science", "Probability distributions, central limit theorem, and hypothesis testing.", "Vfo5le260yo", "Dr. B. Ravindran", "IIT Madras", "NPTEL", "35:10",
             "Applied inferential statistics: Z-tests, T-tests, ANOVA, Chi-Square tests, and p-values.",
             "### Overview\\nApply inferential statistics, hypothesis testing, and p-value significance analysis.\\n\\n### Key Concepts\\n- Null vs Alternative Hypothesis ($H_0$ vs $H_1$)\\n- Student's T-Test\\n- p-Value Significance Threshold ($\\alpha = 0.05$)",
             {"id": 1, "question": "If a hypothesis test yields a p-value of 0.02 with significance level alpha = 0.05, what is the conclusion?", "options": ["Reject the Null Hypothesis (statistically significant)", "Fail to reject Null Hypothesis", "Accept Null Hypothesis as 100% true", "Test is invalid"], "answer": "Reject the Null Hypothesis (statistically significant)", "explanation": "When p-value < alpha (0.02 < 0.05), we reject the Null Hypothesis in favor of the Alternative."},
             {"id": 2, "question": "What does the Central Limit Theorem state?", "options": ["Sample means approximate a Normal distribution as sample size increases, regardless of population shape", "All datasets are normally distributed", "Sample size must equal 100", "Variance always equals mean"], "answer": "Sample means approximate a Normal distribution as sample size increases, regardless of population shape", "explanation": "CLT proves sample means tend toward a Gaussian normal distribution for large N."},
             {"id": 3, "question": "Which statistical test compares means across 3 or more independent groups?", "options": ["ANOVA", "Paired T-test", "Z-test", "Chi-Square Test"], "answer": "ANOVA", "explanation": "Analysis of Variance (ANOVA) tests whether group means differ across 3+ categories.")),

            ("SQL for Data Analytics", "Relational database querying, joins, window functions, and aggregation.", "HXV3zeQKqGY", "IIT Madras CS", "IIT Madras", "NPTEL", "33:40",
             "Writing relational SQL queries: SELECT, GROUP BY, HAVING, INNER/LEFT JOINs, and window functions.",
             "### Overview\\nExecute relational SQL queries, table joins, and analytical window functions.\\n\\n### Key Concepts\\n- INNER, LEFT, and FULL OUTER Joins\\n- GROUP BY and HAVING Clause Filters\\n- Window Functions (`ROW_NUMBER() OVER (...)`)",
             {"id": 1, "question": "What SQL clause filters aggregated group results after GROUP BY?", "options": ["HAVING", "WHERE", "ORDER BY", "FILTER"], "answer": "HAVING", "explanation": "HAVING filters aggregated group rows, whereas WHERE filters individual rows before grouping."},
             {"id": 2, "question": "Which SQL window function assigns sequential integers to rows within a partition?", "options": ["ROW_NUMBER()", "COUNT()", "SUM()", "DENSE_RANK()"], "answer": "ROW_NUMBER()", "explanation": "ROW_NUMBER() assigns sequential 1-based integers to ordered partition rows."},
             {"id": 3, "question": "What is returned by a LEFT JOIN when no match exists in the right table?", "options": ["NULL values for right table columns", "The row is omitted completely", "An error is thrown", "Zero for all strings"], "answer": "NULL values for right table columns", "explanation": "LEFT JOIN retains all left rows, filling missing right column matches with NULL.")),

            ("Data Storytelling & Dashboards", "Translating analytical findings into executive insights and reports.", "yZTB-F-Z_08", "NPTEL Data Analytics", "IIT Madras", "NPTEL", "27:50",
             "Communicating data insights effectively, metric design, KPI tracking, and building dashboards.",
             "### Overview\\nDesign executive dashboards and present data insights with clear storytelling.\\n\\n### Key Concepts\\n- Key Performance Indicators (KPIs)\\n- Executive Data Storytelling\\n- Dashboard Wireframing",
             {"id": 1, "question": "What is the primary goal of data storytelling?", "options": ["To show raw database tables", "To translate complex data findings into actionable business insights", "To maximize chart colors", "To hide negative metrics"], "answer": "To translate complex data findings into actionable business insights", "explanation": "Data storytelling bridges statistical findings with executive decision-making."},
             {"id": 2, "question": "Which chart type is best suited for showing trends over continuous time?", "options": ["Line Chart", "Pie Chart", "Scatter Plot", "Treemap"], "answer": "Line Chart", "explanation": "Line charts effectively display continuous time series trend patterns."},
             {"id": 3, "question": "What is a Key Performance Indicator (KPI)?", "options": ["A quantifiable metric measuring progress toward critical business objectives", "A random database column", "A Python function name", "A SQL keyword"], "answer": "A quantifiable metric measuring progress toward critical business objectives", "explanation": "KPIs focus analytical attention on key strategic outcomes.")),

            ("End-to-End Data Science Project", "Complete data science case study from raw dataset to executive report.", "Wqmtf9SACag", "IIT Madras Capstone Team", "IIT Madras", "NPTEL", "38:00",
             "Executing an end-to-end data science capstone project: raw data ingesting, EDA, modeling, and insights.",
             "### Overview\\nExecute a full data science project from raw data ingestion to executive delivery.\\n\\n### Key Concepts\\n- Capstone Project Pipeline\\n- Statistical Model Benchmarking\\n- Insights & Recommendations",
             {"id": 1, "question": "What document summarizes project findings, methodology, and recommendations for stakeholders?", "options": ["Executive Analytics Report", "Git log", "Pipfile", "Database schema file"], "answer": "Executive Analytics Report", "explanation": "An Executive Analytics Report synthesizes analytical conclusions for decision makers."},
             {"id": 2, "question": "Why is reproducibility critical in data science projects?", "options": ["To ensure analysis can be audited and verified independently", "To make files larger", "It is optional", "To hide code"], "answer": "To ensure analysis can be audited and verified independently", "explanation": "Reproducible code and data pipelines ensure peer validation and auditability."},
             {"id": 3, "question": "What final check should be performed before delivering analytical conclusions?", "options": ["Verify data integrity, check assumptions, and validate model edge cases", "Delete all plots", "Rename Python files", "Uninstall packages"], "answer": "Verify data integrity, check assumptions, and validate model edge cases", "explanation": "Validating data integrity and statistical assumptions prevents erroneous recommendations.")
            )
        ]

        mods["data-science"] = make_course_mods("ds", "Data Science", ds_custom)

        # 3. FORWARD DEPLOYED ENGINEERING (fde)
        fde_custom = [
            ("FDE Foundations & Customer Systems", "Role of Forward Deployed Engineers in client environments.", "Sxxw3q6cu84", "IIT Madras Distributed Systems", "IIT Madras", "31:20",
             "Role of FDEs bridging AI models with production client environments.",
             "### Overview\\nForward Deployed Engineers bridge complex core algorithms with real customer architectures and production SLAs.\\n\\n### Key Concepts\\n- Client Integration Boundaries\\n- Deployment SLAs (99.9% Uptime)\\n- Security & Compliance Limits",
             {"id": 1, "question": "What distinguishes Forward Deployed Engineers from traditional Software Engineers?", "options": ["FDEs only write front-end code", "FDEs deploy and integrate AI solutions directly in client production environments", "FDEs do not code", "FDEs only manage DB indexes"], "answer": "FDEs deploy and integrate AI solutions directly in client production environments", "explanation": "FDEs bridge core algorithms with enterprise client architectures and operational SLAs."},
             {"id": 2, "question": "What is an SLA in enterprise systems?", "options": ["Service Level Agreement defining performance and uptime guarantees", "Single Line Algorithm", "System Load Analysis", "Secret Locking Architecture"], "answer": "Service Level Agreement defining performance and uptime guarantees", "explanation": "SLA contracts commit systems to specific availability and latency metrics."},
             {"id": 3, "question": "Why is client environment isolation important in enterprise deployments?", "options": ["To enforce data security, privacy, and compliance boundaries", "To make installation slower", "To prevent system updates", "It is not important"], "answer": "To enforce data security, privacy, and compliance boundaries", "explanation": "Client isolation guarantees data security and complies with enterprise privacy laws.")),

            ("Problem Discovery & Requirements", "Translating business requirements into technical system specifications.", "y8OnoxKotPQ", "Software Architecture Series", "IIT Madras", "29:00",
             "System requirement discovery, API contract design, and non-functional requirements.",
             "### Overview\\nGather client requirements and draft formal technical architecture contracts.\\n\\n### Key Concepts\\n- Functional vs Non-Functional Requirements\\n- Latency Targets (<100ms P99)\\n- Data Payload Interface Specs",
             {"id": 1, "question": "What is a non-functional requirement in system design?", "options": ["A broken feature", "A system quality attribute like latency, throughput, or uptime SLA", "A user interface button color", "A database column name"], "answer": "A system quality attribute like latency, throughput, or uptime SLA", "explanation": "Non-functional requirements specify operational metrics like P99 latency and availability."},
             {"id": 2, "question": "What does P99 latency measure?", "options": ["Average latency", "The maximum response time experienced by 99% of requests", "99 requests per second", "Error percentage"], "answer": "The maximum response time experienced by 99% of requests", "explanation": "P99 latency means 99% of requests finish faster than this threshold value."},
             {"id": 3, "question": "What artifact specifies request/response data formats between microservices?", "options": ["API Contract Spec (e.g. OpenAPI/Swagger)", "README file", "CSS stylesheet", "Cron job schedule"], "answer": "API Contract Spec (e.g. OpenAPI/Swagger)", "explanation": "OpenAPI specifications define structured payload formats and endpoint contracts.")),

            ("System Architecture & Design Patterns", "Designing scalable microservices, gateway routers, and messaging buses.", "i53Gi_K3o7I", "IIT Madras Engineering", "IIT Madras", "34:50",
             "Architectural design patterns: microservices, pub/sub, API gateways, load balancing.",
             "### Overview\\nArchitect resilient enterprise systems using pub/sub queues and microservice gateways.\\n\\n### Key Concepts\\n- API Gateway Routers\\n- Event-Driven Pub/Sub Buses\\n- Horizontal Auto-Scaling",
             {"id": 1, "question": "What pattern decouples service producers from consumers in distributed systems?", "options": ["Publish-Subscribe (Pub/Sub) Messaging Queue", "Monolithic Singlet", "Direct Hardcoded Invocation", "Static File Copy"], "answer": "Publish-Subscribe (Pub/Sub) Messaging Queue", "explanation": "Pub/Sub decouples event producers from asynchronous message consumers."},
             {"id": 2, "question": "What component distributes incoming HTTP traffic across a pool of backend servers?", "options": ["Load Balancer", "Database Index", "Compiler", "Linter"], "answer": "Load Balancer", "explanation": "Load balancers distribute traffic to maintain high availability and throughput."},
             {"id": 3, "question": "What is horizontal scaling?", "options": ["Adding more RAM to a single machine", "Adding more server instances to a distributed pool", "Refactoring code", "Deleting database rows"], "answer": "Adding more server instances to a distributed pool", "explanation": "Horizontal scaling increases capacity by adding multiple machine instances.")),

            ("APIs & Systems Integration", "Building robust REST APIs, gRPC services, and webhooks.", "0sOvCWFmrtA", "FastAPI & REST Engineering", "IIT Madras", "32:10",
             "Constructing production API interfaces using FastAPI, OpenAPI, and authentication headers.",
             "### Overview\\nBuild production REST and gRPC API endpoints with bearer authentication.\\n\\n### Key Concepts\\n- Bearer Token Authentication\\n- HTTP Verbs (GET, POST, PUT, DELETE)\\n- Status Codes (200, 400, 401, 404, 500)",
             {"id": 1, "question": "Which HTTP status code signifies unauthorized access due to invalid auth headers?", "options": ["200 OK", "401 Unauthorized", "404 Not Found", "500 Server Error"], "answer": "401 Unauthorized", "explanation": "HTTP 401 indicates missing or invalid authentication credentials."},
             {"id": 2, "question": "Why is gRPC preferred over REST for internal microservice communication?", "options": ["gRPC uses binary Protocol Buffers over HTTP/2, offering lower serialization latency", "gRPC uses HTML", "gRPC is readable in text editors", "gRPC requires no code"], "answer": "gRPC uses binary Protocol Buffers over HTTP/2, offering lower serialization latency", "explanation": "gRPC leverages Protobuf binary encoding and HTTP/2 multiplexing for speed."},
             {"id": 3, "question": "What HTTP header typically conveys JWT user authentication tokens?", "options": ["Authorization: Bearer <token>", "Content-Type", "Accept-Language", "User-Agent"], "answer": "Authorization: Bearer <token>", "explanation": "Authorization headers carry Bearer tokens for API endpoint authentication.")),

            ("Real-Time Data Pipelines", "Streaming data processing with Kafka, queues, and ETL pipelines.", "R87354-15V4", "Kafka & Streaming Systems", "IIT Madras", "36:00",
             "Building real-time ETL streaming pipelines, message queues, and backpressure.",
             "### Overview\\nProcess continuous data streams using Apache Kafka and stream buffering.\\n\\n### Key Concepts\\n- Event Streaming Topics\\n- Consumer Groups\\n- Backpressure Handling",
             {"id": 1, "question": "What handles consumer speed mismatch in high-volume stream pipelines?", "options": ["Backpressure and message queue buffering", "Deleting data", "Hard coding delays", "Shutting down servers"], "answer": "Backpressure and message queue buffering", "explanation": "Queues buffer bursts while backpressure signals producers to slow ingestion rates."},
             {"id": 2, "question": "In Apache Kafka, what unit partitions messages for parallel consumption?", "options": ["Topic Partition", "Database Index", "Git Commit", "RAM Sector"], "answer": "Topic Partition", "explanation": "Kafka topics are split into partitions to enable parallel processing across consumer instances."},
             {"id": 3, "question": "What property ensures processing an event multiple times produces the exact same outcome?", "options": ["Idempotency", "Concurrency", "Polymorphism", "Inheritance"], "answer": "Idempotency", "explanation": "Idempotent operations yield identical results regardless of execution count.")),

            ("AI / LLM Application Integration", "Integrating Large Language Models, embeddings, and vector databases into customer apps.", "Lmy4sm0F6N0", "RAG & Vector DB Integration", "IIT Madras", "33:45",
             "Production AI integration: LLM orchestration, prompt engineering, and vector DB (RAG).",
             "### Overview\\nBuild Retrieval-Augmented Generation (RAG) applications using vector databases.\\n\\n### Key Concepts\\n- Dense Embedding Vectors\\n- Cosine Similarity Search\\n- Context Retrieval Injection",
             {"id": 1, "question": "What does RAG stand for in enterprise AI architectures?", "options": ["Retrieval-Augmented Generation", "Random Access Graph", "Realtime API Gateway", "Recursive Array Group"], "answer": "Retrieval-Augmented Generation", "explanation": "RAG fetches relevant document context from vector indexes before sending LLM prompts."},
             {"id": 2, "question": "Which mathematical metric measures similarity between normalized embedding vectors?", "options": ["Cosine Similarity", "Euclidean Distance", "Pearson correlation", "Mean Absolute Error"], "answer": "Cosine Similarity", "explanation": "Cosine similarity measures the cosine of the angle between high-dimensional vector embeddings."},
             {"id": 3, "question": "Why use vector databases for LLM applications?", "options": ["To perform fast approximate nearest-neighbor similarity searches on high-dimensional embeddings", "To store relational SQL tables", "To host CSS files", "To replace compilers"], "answer": "To perform fast approximate nearest-neighbor similarity searches on high-dimensional embeddings", "explanation": "Vector DBs index dense embeddings for sub-millisecond semantic search retrieval.")),

            ("Deployment & Infrastructure", "Containerization with Docker, Kubernetes orchestration, and cloud deployment.", "fzW7a5Q1n4c", "Docker & Kubernetes Containerization", "IIT Madras", "35:30",
             "Packaging applications into OCI Docker containers, writing Kubernetes deployment manifests.",
             "### Overview\\nPackage services into immutable Docker containers and orchestrate with Kubernetes.\\n\\n### Key Concepts\\n- Dockerfile Image Instructions\\n- Kubernetes Pods & Services\\n- Environment Secret Injection",
             {"id": 1, "question": "What instruction defines the base OS container image in a Dockerfile?", "options": ["FROM", "RUN", "CMD", "COPY"], "answer": "FROM", "explanation": "The FROM instruction sets the initial base container image (e.g. FROM python:3.11-slim)."},
             {"id": 2, "question": "What is the basic execution deployment unit in Kubernetes?", "options": ["Pod", "Cluster", "Node", "Docker Daemon"], "answer": "Pod", "explanation": "A Pod is the smallest deployable compute unit in Kubernetes, wrapping one or more containers."},
             {"id": 3, "question": "Why should sensitive database passwords be injected via Secrets rather than baked into Docker images?", "options": ["To prevent credential exposure in public registries and enable rotation", "Docker images cannot store text", "It speeds up builds", "Kubernetes requires it"], "answer": "To prevent credential exposure in public registries and enable rotation", "explanation": "Secrets isolate sensitive keys from image binaries, preventing accidental registry leaks.")),

            ("Observability, Telemetry & Debugging", "Monitoring application health, Prometheus metrics, OpenTelemetry, and structured logging.", "7B1u8Pcx2H8", "Production System Monitoring", "IIT Madras", "28:40",
             "Implementing system observability: distributed tracing, Prometheus metrics, Grafana dashboards.",
             "### Overview\\nMonitor production systems with structured JSON logs, Prometheus metrics, and distributed traces.\\n\\n### Key Concepts\\n- Structured JSON Logging\\n- Prometheus Counters & Gauges\\n- Distributed Trace Spans",
             {"id": 1, "question": "Which log format allows automated parsing by log aggregation platforms like ELK or Grafana Loki?", "options": ["Structured JSON", "Plain unformatted text", "Binary dump", "Word document"], "answer": "Structured JSON", "explanation": "Structured JSON log lines enable instant field indexing and automated log query filtering."},
             {"id": 2, "question": "Which Prometheus metric type monotonically increases to count events like requests served?", "options": ["Counter", "Gauge", "Histogram", "Summary"], "answer": "Counter", "explanation": "Prometheus Counters only increase (or reset on restart), ideal for request totals."},
             {"id": 3, "question": "What does distributed tracing track across microservices?", "options": ["The journey of a request as it traverses multiple microservice boundaries", "Disk space usage", "Developer commit counts", "CSS render speeds"], "answer": "The journey of a request as it traverses multiple microservice boundaries", "explanation": "Distributed tracing tracks request spans across microservices to isolate bottleneck latencies.")),

            ("Customer-Facing Engineering & SLAs", "Managing customer integrations, uptime guarantees, and incident response.", "91uR967CkWg", "Enterprise Production SLA", "IIT Madras", "30:15",
             "Managing production SLAs, zero-downtime rolling upgrades, blue-green deployments, and RCA.",
             "### Overview\\nMaintain client SLAs with zero-downtime blue-green deployments and Root Cause Analysis (RCA).\\n\\n### Key Concepts\\n- Blue-Green Deployment Strategy\\n- Blameless Root Cause Analysis (RCA)\\n- Maintenance Window Scheduling",
             {"id": 1, "question": "What is a Blue-Green deployment strategy?", "options": ["Running two identical environments (Blue active, Green staging) and switching traffic instantly", "Deploying code only on weekends", "Testing code on user laptops", "Deleting old databases"], "answer": "Running two identical environments (Blue active, Green staging) and switching traffic instantly", "explanation": "Blue-Green deployments minimize downtime and risk by routing traffic between identical environments."},
             {"id": 2, "question": "What is the main goal of a Blameless Post-Mortem / RCA?", "options": ["Identify systemic process/technical flaws to prevent recurrence without assigning individual fault", "Fire the engineer who caused the outage", "Hide incident details", "Blame third-party vendors"], "answer": "Identify systemic process/technical flaws to prevent recurrence without assigning individual fault", "explanation": "Blameless RCAs focus on systemic fixes to increase system resilience."},
             {"id": 3, "question": "What uptime percentage corresponds to 'three nines' availability?", "options": ["99.9%", "90.0%", "99.0%", "99.999%"], "answer": "99.9%", "explanation": "Three nines availability allows a maximum of ~8.76 hours downtime per year.")),

            ("End-to-End FDE Capstone System", "Building and deploying an enterprise AI application end-to-end.", "pTFZFxd4hOI", "IIT Enterprise Capstone", "IIT Madras", "40:00",
             "Complete Forward Deployed Engineering capstone: architecting, AI integration, containerization, and telemetry.",
             "### Overview\\nBuild and deploy a complete Forward Deployed Engineering enterprise platform capstone.\\n\\n### Key Concepts\\n- End-to-End FDE Architecture\\n- Integrated SLA Telemetry\\n- Production Readiness Audit",
             {"id": 1, "question": "What is the final verification step before client sign-off on an FDE deployment?", "options": ["Production Readiness Audit and SLA Load Testing", "Deleting source code", "Writing raw documentation", "Renaming repositories"], "answer": "Production Readiness Audit and SLA Load Testing", "explanation": "Production readiness audits verify security, load capacity, failover, and SLA compliance."},
             {"id": 2, "question": "How do telemetry metrics assist FDEs during client onboarding?", "options": ["By providing real-time visibility into integration health, latency spikes, and error spikes", "They reduce cloud bills to zero", "They eliminate software bugs automatically", "They bypass firewalls"], "answer": "By providing real-time visibility into integration health, latency spikes, and error spikes", "explanation": "Telemetry gives immediate visibility into system performance during client deployment."},
             {"id": 3, "question": "Why is idempotency essential in customer-facing background job processors?", "options": ["To ensure duplicate retried jobs do not cause duplicate charges or state corruption", "It makes code run faster", "It uses less memory", "It is required by Docker"], "answer": "To ensure duplicate retried jobs do not cause duplicate charges or state corruption", "explanation": "Idempotent job execution prevents duplicate operations when network retries occur."))
        ]

        mods["forward-deployed-engineering"] = make_course_mods("fde", "Forward Deployed Engineering", fde_custom)

        # 4. PYTHON PROGRAMMING (py)
        py_custom = [
            ("Python Fundamentals", "Python installation, syntax, variables, data types, and basic I/O.", "_uQrJ0TkZlc", "Dr. B. Ravindran", "IIT Madras", "NPTEL", "27:30",
             "Introduction to Python programming: interpreted execution, dynamic typing, primitives, and print/input.",
             "### Overview\\nMaster core Python syntax, primitive types, dynamic typing, and console I/O.\\n\\n### Key Concepts\\n- Primitive Data Types (int, float, str, bool)\\n- Dynamic Typing Paradigm\\n- `print()` and `input()` I/O Functions",
             {"id": 1, "question": "Which of the following data types in Python is immutable?", "options": ["List", "Dictionary", "Tuple", "Set"], "answer": "Tuple", "explanation": "Tuples cannot be modified after creation, ensuring element immutability."},
             {"id": 2, "question": "What is the output of `type(3.14)` in Python?", "options": ["<class 'int'>", "<class 'float'>", "<class 'str'>", "<class 'double'>"], "answer": "<class 'float'>", "explanation": "Floating point literals in Python belong to the float class."},
             {"id": 3, "question": "What does Python's `input()` function always return?", "options": ["int", "float", "str", "bool"], "answer": "str", "explanation": "input() captures user console input as a string data type.")),

            ("Control Flow & Conditionals", "If-else branching, boolean logic, for loops, and while loops.", "PqFKRqpHrjw", "IIT Python Series", "IIT Madras", "29:15",
             "Mastering program execution flow: conditional statements, truthy/falsy evaluation, loop iteration, and range().",
             "### Overview\\nControl execution flow using conditionals, boolean operations, and loops.\\n\\n### Key Concepts\\n- `if` / `elif` / `else` Conditional Branching\\n- `for` and `while` Loops\\n- `break` and `continue` Statements",
             {"id": 1, "question": "What list of numbers is generated by `list(range(2, 8, 2))`?", "options": ["[2, 4, 6]", "[2, 3, 4, 5, 6, 7, 8]", "[2, 4, 6, 8]", "[4, 6, 8]"], "answer": "[2, 4, 6]", "explanation": "range(start=2, stop=8, step=2) produces 2, 4, and 6 (excluding upper bound 8)."},
             {"id": 2, "question": "What statement immediately exits out of the current enclosing loop?", "options": ["break", "continue", "pass", "return"], "answer": "break", "explanation": "The break keyword terminates the innermost enclosing loop immediately."},
             {"id": 3, "question": "Which of the following values evaluates to Falsy in Python boolean context?", "options": ["1", "[1, 2]", "0", "'Hello'"], "answer": "0", "explanation": "Numeric 0, empty string '', empty list [], and None evaluate to Falsy.")),

            ("Functions & Modular Programming", "Defining functions, parameters, return values, and scope rules.", "9Os0o3wzS_I", "IIT Madras CS", "IIT Madras", "31:00",
             "Writing reusable functions, positional vs keyword arguments, default parameters, *args, and **kwargs.",
             "### Overview\\nStructure code into reusable functions with positional arguments and variable keyword args.\\n\\n### Key Concepts\\n- Function Definition (`def`)\\n- `*args` (Positional) & `**kwargs` (Keyword)\\n- Local vs Global Variable Scope",
             {"id": 1, "question": "What syntax captures an arbitrary number of keyword arguments in a function definition?", "options": ["*args", "**kwargs", "&params", "$vars"], "answer": "**kwargs", "explanation": "**kwargs captures arbitrary keyword arguments as a dictionary."},
             {"id": 2, "question": "What value does a Python function return if no explicit `return` statement is executed?", "options": ["0", "None", "False", "Empty string"], "answer": "None", "explanation": "Functions without explicit return statements return None by default."},
             {"id": 3, "question": "Where are variables defined inside a function body scoped?", "options": ["Global scope", "Local scope within function", "Module scope", "System environment"], "answer": "Local scope within function", "explanation": "Variables declared inside function bodies belong to that function's local scope.")),

            ("Python Data Structures", "Lists, Tuples, Dictionaries, and Sets manipulation.", "W8KRzm-Apbo", "Prof. Andrew Ng", "Stanford / NPTEL", "33:20",
             "Working with composite data structures: list slicing, tuple immutability, dictionary lookups, and set ops.",
             "### Overview\\nMaster composite data collections: lists, tuples, dictionaries, and sets.\\n\\n### Key Concepts\\n- List Slicing (`lst[start:stop:step]`)\\n- Dictionary Key-Value Access (`dict.get(key, default)`)\\n- Set Uniqueness & Venn Operations",
             {"id": 1, "question": "Which data structure guarantees unique, non-duplicate elements in Python?", "options": ["List", "Tuple", "Set", "Dictionary"], "answer": "Set", "explanation": "Sets store unordered collections of distinct, unique elements."},
             {"id": 2, "question": "How do you safely fetch a key from a dictionary without raising KeyError if missing?", "options": ["dict[key]", "dict.get(key, default)", "dict.fetch(key)", "dict.find(key)"], "answer": "dict.get(key, default)", "explanation": "dict.get() returns None or a specified default value if the key is absent."},
             {"id": 3, "question": "What is the average time complexity for searching a key in a Python dictionary?", "options": ["O(1)", "O(N)", "O(N log N)", "O(N^2)"], "answer": "O(1)", "explanation": "Python dictionaries use hash tables, offering O(1) average lookup time.")),

            ("Modules, Packages & Virtual Environments", "Organizing Python code into modules and managing dependencies.", "C-gEQdGVXbk", "IIT NPTEL", "IIT Madras", "26:40",
             "Creating custom Python modules, importing packages, using pip, and isolating dependencies using venv.",
             "### Overview\\nOrganize software into modular packages and isolate project dependencies with virtualenv.\\n\\n### Key Concepts\\n- Python Import System (`import module`)\\n- Package Index (`pip install`)\\n- Virtual Environments (`python -m venv venv`)",
             {"id": 1, "question": "What is the primary purpose of creating a Python virtual environment (venv)?", "options": ["To speed up Python execution", "To isolate project dependencies and avoid package version conflicts", "To compile Python to C++", "To encrypt source code"], "answer": "To isolate project dependencies and avoid package version conflicts", "explanation": "Virtual environments isolate project packages, preventing version collisions across projects."},
             {"id": 2, "question": "Which file specifies package dependencies for installation via `pip install -r`?", "options": ["requirements.txt", "package.json", "CMakeLists.txt", "Makefile"], "answer": "requirements.txt", "explanation": "requirements.txt lists target package names and pinned version numbers."},
             {"id": 3, "question": "What special file inside a folder marks it as a Python package directory?", "options": ["__init__.py", "main.py", "setup.json", "index.py"], "answer": "__init__.py", "explanation": "__init__.py informs Python that a directory should be treated as a package.")),

            ("Object-Oriented Programming (OOP)", "Classes, objects, attributes, methods, inheritance, and encapsulation.", "Jeznw_7DlB0", "Dr. B. Ravindran", "IIT Madras", "NPTEL", "35:00",
             "Object-Oriented Programming concepts: classes, __init__ constructor, inheritance, and dunder methods.",
             "### Overview\\nBuild modular, object-oriented software using classes, inheritance, and dunder methods.\\n\\n### Key Concepts\\n- Class Definition & `__init__` Constructor\\n- Instance (`self`) vs Class Variables\\n- Inheritance & `super()` Method Calls",
             {"id": 1, "question": "What parameter is automatically passed to instance methods in Python classes to reference the current instance?", "options": ["this", "self", "cls", "me"], "answer": "self", "explanation": "self represents the current instance of the class being operated on."},
             {"id": 2, "question": "Which special method initializes a newly instantiated object's attributes?", "options": ["__init__", "__new__", "__construct__", "__start__"], "answer": "__init__", "explanation": "__init__ acts as the constructor method initializing instance variables."},
             {"id": 3, "question": "How does a child class invoke a parent class's overridden method?", "options": ["super().method_name()", "parent().method_name()", "base.method_name()", "this.method_name()"], "answer": "super().method_name()", "explanation": "super() provides access to parent class methods and constructors.")),

            ("File Handling & REST API Consumption", "Reading/writing files, JSON processing, and requests library.", "4mX0uBBqzzg", "IIT Madras", "IIT Madras", "30:50",
             "Interacting with disk files (open/read/write), parsing JSON, and making HTTP requests with requests.",
             "### Overview\\nPerform disk file I/O operations and consume REST API endpoints using Python requests.\\n\\n### Key Concepts\\n- Context Manager File I/O (`with open(...)`)\\n- `json.loads()` vs `json.dumps()`\\n- HTTP Requests (`requests.get()` / `requests.post()`)",
             {"id": 1, "question": "Why is the `with open(...) as f:` context manager preferred for file I/O?", "options": ["It automatically closes the file handle even if an exception occurs", "It encrypts file contents", "It speeds up disk reads", "It deletes temporary files"], "answer": "It automatically closes the file handle even if an exception occurs", "explanation": "Context managers guarantee file resources are safely closed upon exiting the block."},
             {"id": 2, "question": "Which method parses a JSON string into a Python dictionary?", "options": ["json.loads()", "json.dumps()", "json.write()", "json.parse()"], "answer": "json.loads()", "explanation": "json.loads() (load string) deserializes a JSON string into a Python dictionary."},
             {"id": 3, "question": "Which third-party library is standard for making HTTP GET and POST requests in Python?", "options": ["requests", "http_runner", "curl_py", "fetcher"], "answer": "requests", "explanation": "The requests library is the standard Python package for HTTP communication.")),

            ("Error Handling & Unit Testing", "Try-except exception handling, custom exceptions, and pytest testing.", "NIWwJbo-9_8", "Python Testing Series", "IIT Madras", "NPTEL", "28:30",
             "Writing resilient Python software: catching exceptions (try/except/finally) and writing pytest unit tests.",
             "### Overview\\nWrite resilient software with exception handling blocks and automated pytest suites.\\n\\n### Key Concepts\\n- `try` / `except` / `else` / `finally` Blocks\\n- Custom Exception Hierarchy\\n- `pytest` Assertion Testing (`assert x == y`)",
             {"id": 1, "question": "Which block in exception handling executes code regardless of whether an exception occurred?", "options": ["finally", "except", "else", "try"], "answer": "finally", "explanation": "The finally block executes cleanup code unconditionally."},
             {"id": 2, "question": "How do you raise a custom exception in Python?", "options": ["raise CustomError('message')", "throw CustomError('message')", "error CustomError('message')", "signal CustomError('message')"], "answer": "raise CustomError('message')", "explanation": "The raise keyword instantiates and throws exceptions in Python."},
             {"id": 3, "question": "What Python keyword is used to test condition truths in pytest unit test functions?", "options": ["assert", "verify", "check", "test"], "answer": "assert", "explanation": "assert checks condition truth values, raising AssertionError on failure.")),

            ("Advanced Python Features", "Generators, decorators, context managers, and itertools.", "D48i5W8T9fU", "NPTEL Advanced Python", "IIT Madras", "32:15",
             "Advanced Python paradigms: generator functions with yield, function decorators (@decorator), and itertools.",
             "### Overview\\nMaster advanced Python paradigms: memory-efficient generators, decorators, and context managers.\\n\\n### Key Concepts\\n- Generator Functions (`yield`)\\n- Decorator Functions (`@decorator`)\\n- Custom Context Managers (`__enter__` & `__exit__`)",
             {"id": 1, "question": "What keyword turns a standard Python function into a memory-efficient generator?", "options": ["yield", "return", "generate", "stream"], "answer": "yield", "explanation": "yield pauses function execution and returns a generator iterator value."},
             {"id": 2, "question": "What is a Python decorator?", "options": ["A function that takes another function as an argument and extends its behavior without modifying it", "A CSS style for console output", "A database wrapper", "A variable type"], "answer": "A function that takes another function as an argument and extends its behavior without modifying it", "explanation": "Decorators wrap functions to extend functionality dynamically (@decorator)."},
             {"id": 3, "question": "Which dunder methods must be implemented by a class to support the `with` context manager statement?", "options": ["__enter__ and __exit__", "__init__ and __del__", "__open__ and __close__", "__start__ and __stop__"], "answer": "__enter__ and __exit__", "explanation": "__enter__ and __exit__ define context manager setup and teardown hooks.")),

            ("Python Capstone Project", "Building a complete command-line or API application using Python.", "XGf2Gom65nE", "IIT Python Capstone", "IIT Madras", "36:00",
             "Designing and building a complete Python capstone software application integrating OOP, API calls, and storage.",
             "### Overview\\nBuild a standalone Python capstone application integrating OOP, API calls, and error handling.\\n\\n### Key Concepts\\n- Capstone System Design\\n- Clean Code Architecture\\n- Package Distribution",
             {"id": 1, "question": "What principle recommends keeping software modules focused on a single responsibility?", "options": ["Single Responsibility Principle (SRP)", "Global State Principle", "Monolithic Principle", "Duplication Principle"], "answer": "Single Responsibility Principle (SRP)", "explanation": "SRP states that a module or class should have only one reason to change."},
             {"id": 2, "question": "What command builds and installs a Python package locally in editable mode?", "options": ["pip install -e .", "python build.py", "pip make", "python setup.py run"], "answer": "pip install -e .", "explanation": "pip install -e . installs a local package in editable mode for development."},
             {"id": 3, "question": "Why include docstrings inside Python functions and classes?", "options": ["To provide readable inline documentation and enable automatic doc generation", "To speed up execution", "To pass compiler checks", "It is required by Linux"], "answer": "To provide readable inline documentation and enable automatic doc generation", "explanation": "Docstrings document expected parameters, returns, and purpose for maintainability.")
            )
        ]

        mods["python"] = make_course_mods("py", "Python Programming", py_custom)

        return mods

    all_mods_dict = build_all_modules()

    print("Seeding Course Modules, Videos, and Assessments for ALL 4 COURSES (40 Modules total)...")
    module_ids = {}

    for c_slug, mod_list in all_mods_dict.items():
        c_id = course_ids[c_slug]
        for m in mod_list:
            cursor.execute("""
            INSERT INTO modules (course_id, slug, title, description, order_index, is_unlocked, content)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (c_id, m["slug"], m["title"], m["desc"], m["order"], 1 if m["order"] == 1 else 0, m["content"]))
            m_id = cursor.lastrowid
            module_ids[m["slug"]] = m_id

            canonical_id = get_youtube_video_id(m["yt_id"])
            video_url = f"https://www.youtube.com/watch?v={canonical_id}"
            embed_url = f"https://www.youtube-nocookie.com/embed/{canonical_id}?rel=0&playsinline=1"

            cursor.execute("""
            INSERT INTO videos (module_id, title, provider, video_id, video_url, embed_url, professor, institution, source, duration, transcript, is_embeddable)
            VALUES (?, ?, 'youtube', ?, ?, ?, ?, ?, ?, ?, ?, 1)
            """, (m_id, m["title"], canonical_id, video_url, embed_url, m["prof"], m["inst"], m["src"], m["dur"], m["trans"]))

            # Seed Assessment for every module
            cursor.execute("""
            INSERT INTO assessments (module_id, questions_json)
            VALUES (?, ?)
            """, (m_id, json.dumps(m["questions"])))

    print("Seeding Interconnected Projects for ALL 4 COURSES...")
    
    def make_proj(course_id, p_num, title, desc, obj, build, concepts, reqs, tasks, output, tests, hints, starter, is_final, m1, m2):
        return (
            course_id, p_num, title, desc, obj, build,
            json.dumps(concepts), json.dumps(reqs), json.dumps(tasks),
            output, json.dumps(tests), json.dumps(hints),
            starter, is_final, m1, m2, m2
        )

    projects_list = []
    
    # 1. APPLIED MACHINE LEARNING PROJECTS
    aml_c_id = course_ids["applied-machine-learning"]
    projects_list.extend([
        make_proj(aml_c_id, 1, "Mini Project 01 — Build a Data Cleaning & Vectorization Tool",
                  "Combine concepts from Module 01 & 02. Build a matrix cleaner pipeline handling NaNs and StandardScaler vectorization.",
                  "Master NumPy array indexing, NaN imputation, and StandardScaler vectorization.",
                  "Write clean_data(X) to impute NaNs with mean and standardize features.",
                  ["NumPy Memory Layout", "NaN Imputation", "StandardScaler Vectorization", "SIMD Operations"],
                  ["Input must handle 2D float arrays", "Impute NaNs with column mean", "Apply Z-score standardization"],
                  ["Check array shapes", "Compute column means", "Subtract mean and divide by std"],
                  "Scaled NumPy array with zero NaNs and unit variance.",
                  [{"input": "[[1.0, 2.0], [np.nan, 4.0], [5.0, 6.0]]", "expected": "Imputed & scaled matrix"}],
                  ["Use np.nanmean() to get column averages"],
                  "import numpy as np\\n\\ndef clean_data(X):\\n    X_clean = np.array(X, dtype=float, copy=True)\\n    # TODO: Implement NaN imputation and scaling\\n    return X_clean\\n", 0, 1, 2),

        make_proj(aml_c_id, 2, "Mini Project 02 — Exploratory Analytics & Feature Pipeline",
                  "Combine concepts from Module 03 & 04. Extend Project 01 with Pearson correlation and One-Hot encoding.",
                  "Integrate Project 01 cleaner with Pandas EDA and one-hot encoding.",
                  "Create FeaturePipeline class utilizing clean_data() from Project 01.",
                  ["Pearson Correlation", "One-Hot Encoding", "Pandas DataFrames"],
                  ["Reuse clean_data() from Project 01", "Compute Pearson correlation", "Perform one-hot encoding"],
                  ["Accept Pandas DataFrame", "Compute correlation matrix", "Encode categorical text"],
                  "Transformed DataFrame and correlation matrix.", [], ["Use pd.get_dummies()"],
                  "import pandas as pd\\nimport numpy as np\\n\\nclass FeaturePipeline:\\n    def transform(self, df):\\n        pass\\n", 0, 3, 4),

        make_proj(aml_c_id, 3, "Mini Project 03 — Predictive Machine Learning Classifier",
                  "Combine concepts from Module 05 & 06. Train Linear and Logistic Regression estimators on Project 02 output.",
                  "Build predictive classifiers on top of Project 01-02 pipeline.",
                  "Create MLPredictionEngine fitting Logistic Regression and Decision Trees.",
                  ["Logistic Regression", "Sigmoid Decision Boundary", "Gini Impurity"],
                  ["Accept transformed features", "Fit Logistic Regression classifier", "Compute validation accuracy"],
                  ["Feed Project 02 features", "Calculate probabilities", "Return fitted model"],
                  "Trained model object with accuracy metric >= 85%.", [], ["Use Sigmoid activation"],
                  "import numpy as np\\n\\nclass MLPredictionEngine:\\n    def fit(self, X, y):\\n        pass\\n", 0, 5, 6),

        make_proj(aml_c_id, 4, "Mini Project 04 — Model Evaluation & Hyperparameter Tuning",
                  "Combine concepts from Module 07 & 08. Extend Project 03 with K-Fold cross-validation and ROC-AUC.",
                  "Master K-Fold cross-validation and hyperparameter search.",
                  "Create ModelTuningEngine performing 5-Fold CV and grid search.",
                  ["Confusion Matrix", "ROC-AUC Diagnostics", "K-Fold Cross Validation"],
                  ["Implement 5-Fold CV loop", "Compute Precision, Recall, F1, ROC-AUC", "Find optimal hyperparameters"],
                  ["Partition dataset into K folds", "Iterate evaluation", "Report confusion matrix"],
                  "Cross-validation metrics summary and best parameters.", [], ["Fit scaler inside folds"],
                  "class ModelTuningEngine:\\n    def cross_validate(self, X, y):\\n        pass\\n", 0, 7, 8),

        make_proj(aml_c_id, 5, "FINAL INTEGRATED PROJECT — End-to-End Production ML System",
                  "Integrate Data Cleaner (MP1) + Feature Pipeline (MP2) + Classifier (MP3) + Tuner (MP4) into a production system.",
                  "Integrate all 4 mini projects into one cohesive production ML service.",
                  "Build ProductionMLSystem orchestrating ingestion -> cleaning -> features -> model -> REST API serving.",
                  ["Full System Architecture", "FastAPI Serving", "Model Serialization", "Production Telemetry"],
                  ["Integrate Project 01 Data Cleaner", "Integrate Project 02 Feature Pipeline", "Integrate Project 03/04 Predictor & Tuner", "Expose REST inference"],
                  ["Construct main class P1->P2->P3->P4", "Add JSON validation", "Provide sample execution"],
                  "Production-ready end-to-end ML system log.", [], ["Use clean modular class architecture"],
                  "class ProductionMLSystem:\\n    def run_pipeline(self, raw_df):\\n        print('=== DEDCODE Production ML System Ready ===')\\n", 1, 9, 10)
    ])

    # 2. DATA SCIENCE PROJECTS
    ds_c_id = course_ids["data-science"]
    projects_list.extend([
        make_proj(ds_c_id, 1, "Mini Project 01 — Data Cleaning & Wrangling Pipeline",
                  "Combine concepts from Module 01 & 02. Build data wrangling script parsing CSVs and normalizing types.",
                  "Master data wrangling, list comprehensions, and data sanitization.",
                  "Build clean_dataset(records) to handle missing values and normalize record types.",
                  ["Data Science Methodology", "Python Analysis", "Data Parsing"],
                  ["Filter invalid records", "Normalize field data types", "Return clean list of dict records"],
                  ["Iterate records", "Apply type conversions", "Remove duplicates"],
                  "Cleaned list of dictionaries.", [], ["Use python list comprehensions"],
                  "def clean_dataset(records):\\n    pass\\n", 0, 1, 2),

        make_proj(ds_c_id, 2, "Mini Project 02 — Exploratory Analytics & Visual Profiler",
                  "Combine concepts from Module 03 & 04. Extend Project 01 with multi-index slicing and correlation heatmaps.",
                  "Extend Project 01 with Pandas DataFrames and correlation metrics.",
                  "Build DataProfiler class extending Project 01 output.",
                  ["Pandas DataFrames", "Data Quality Control", "Correlation Matrix"],
                  ["Reuse Project 01 records", "Compute Pandas summary stats", "Generate correlation table"],
                  ["Load records into DataFrame", "Compute df.describe()", "Output correlation matrix"],
                  "Summary statistics dictionary and correlation matrix.", [], ["Use df.corr()"],
                  "import pandas as pd\\n\\nclass DataProfiler:\\n    def profile(self, df):\\n        pass\\n", 0, 3, 4),

        make_proj(ds_c_id, 3, "Mini Project 03 — Statistical Hypothesis Testing Engine",
                  "Combine concepts from Module 05, 06 & 07. Extend Project 02 by running T-tests and ANOVA.",
                  "Apply statistical hypothesis testing on Project 02 dataset.",
                  "Build HypothesisTestingEngine testing p-values.",
                  ["Inferential Statistics", "T-Test & ANOVA", "p-value Analysis"],
                  ["Accept Project 02 DataFrame", "Run T-Test across groups", "Calculate p-value"],
                  ["Extract numeric columns", "Execute ttest_ind", "Return report"],
                  "Hypothesis test summary report with p-values.", [], ["p-value < 0.05 rejects null"],
                  "class HypothesisTestingEngine:\\n    def test_significance(self, sample_a, sample_b):\\n        pass\\n", 0, 5, 6),

        make_proj(ds_c_id, 4, "Mini Project 04 — SQL Analytics & Window Query Engine",
                  "Combine concepts from Module 07 & 08. Extend Project 03 with SQL window functions (ROW_NUMBER, RANK).",
                  "Execute SQL window functions on hypothesis testing dataset.",
                  "Build SQLAnalyticsEngine using SQLite in-memory tables.",
                  ["SQL Query Optimization", "Window Functions", "Relational Aggregations"],
                  ["Ingest Project 03 tables into SQLite", "Execute ROW_NUMBER() queries", "Output KPI dataset"],
                  ["Create SQLite in-memory table", "Execute window queries", "Return DataFrame"],
                  "SQL analytical query result table.", [], ["Use OVER(PARTITION BY...)"],
                  "import sqlite3\\nimport pandas as pd\\n\\nclass SQLAnalyticsEngine:\\n    def run_query(self, df):\\n        pass\\n", 0, 7, 8),

        make_proj(ds_c_id, 5, "FINAL INTEGRATED PROJECT — End-to-End Enterprise Data Science Platform",
                  "Integrate Data Wrangling (MP1) + Visual Profiler (MP2) + Hypothesis Engine (MP3) + SQL (MP4) into a platform.",
                  "Integrate Projects 01-04 into a complete Data Science platform.",
                  "Build DataScienceCapstonePlatform orchestrating ingestion -> profiling -> testing -> SQL -> reporting.",
                  ["End-to-End Data Science", "Integrated Analytics", "KPI Dashboards"],
                  ["Integrate Project 01 Wrangling", "Integrate Project 02 Profiling", "Integrate Project 03 & 04 Engines", "Generate executive report"],
                  ["Run ingestion -> EDA -> Hypothesis -> SQL -> Report", "Export results"],
                  "Executive Analytics Report & Data Pipeline Output.", [], ["Ensure clean code structure"],
                  "class DataScienceCapstonePlatform:\\n    def run(self, raw_data):\\n        print('=== DEDCODE Data Science Capstone Platform ===')\\n", 1, 9, 10)
    ])

    # 3. FORWARD DEPLOYED ENGINEERING PROJECTS
    fde_c_id = course_ids["forward-deployed-engineering"]
    projects_list.extend([
        make_proj(fde_c_id, 1, "Mini Project 01 — Enterprise API Spec & Gateway Router",
                  "Combine concepts from Module 01 & 02. Build an API contract specification and client gateway router.",
                  "Design API contracts and gateway routing logic for client integration.",
                  "Build GatewayRouter validating request headers and routing payloads.",
                  ["API Contract Design", "FDE Architecture", "Gateway Routing"],
                  ["Validate client auth token", "Parse JSON payload contract", "Return routed response"],
                  ["Parse request header", "Verify API key", "Forward payload"],
                  "Validated API gateway routing response.", [], ["Check authorization header"],
                  "class GatewayRouter:\\n    def route(self, request):\\n        pass\\n", 0, 1, 2),

        make_proj(fde_c_id, 2, "Mini Project 02 — Distributed Microservice Architecture & Pub/Sub",
                  "Combine concepts from Module 03 & 04. Extend Project 01 by implementing an asynchronous pub/sub queue.",
                  "Extend Project 01 Gateway with event-driven pub/sub queue.",
                  "Build MessagePubSubQueue integrated with Project 01 Gateway.",
                  ["Pub/Sub Queue", "Microservices", "REST & gRPC"],
                  ["Ingest requests from Project 01 Gateway", "Publish events to topic", "Consume events asynchronously"],
                  ["Create event queue", "Publish request event", "Process worker task"],
                  "Asynchronous message delivery confirmation.", [], ["Use queue.Queue()"],
                  "import queue\\n\\nclass MessagePubSubQueue:\\n    def publish(self, topic, event):\\n        pass\\n", 0, 3, 4),

        make_proj(fde_c_id, 3, "Mini Project 03 — Real-Time Streaming & LLM RAG Pipeline",
                  "Combine concepts from Module 05 & 06. Extend Project 02 with real-time stream processing and vector RAG.",
                  "Build a real-time stream processor and RAG document retriever.",
                  "Build LLMRAGPipeline processing streaming events.",
                  ["Apache Kafka Streams", "LLM RAG Retrieval", "Vector Embeddings"],
                  ["Ingest events from Project 02 Pub/Sub", "Perform cosine vector similarity", "Generate prompt context"],
                  ["Read event payload", "Compute vector distance", "Inject context into prompt"],
                  "LLM RAG augmented context payload.", [], ["Compute cosine similarity"],
                  "class LLMRAGPipeline:\\n    def query(self, stream_event):\\n        pass\\n", 0, 5, 6),

        make_proj(fde_c_id, 4, "Mini Project 04 — Containerized Kubernetes Deployer & Telemetry",
                  "Combine concepts from Module 07 & 08. Extend Project 03 with Prometheus metrics and JSON logging.",
                  "Package Project 03 RAG pipeline into containerized deployment with telemetry metrics.",
                  "Build TelemetryMonitoringService tracking latency and error rates.",
                  ["Docker Containerization", "Kubernetes Deployment", "Prometheus Metrics"],
                  ["Wrap Project 03 pipeline with latency tracking", "Expose Prometheus /metrics", "Generate JSON logs"],
                  ["Record start time", "Measure duration", "Format Prometheus counter"],
                  "Prometheus metrics payload and JSON trace logs.", [], ["Use time.perf_counter()"],
                  "import time\\nimport json\\n\\nclass TelemetryMonitoringService:\\n    def log_trace(self, service, latency_ms):\\n        pass\\n", 0, 7, 8),

        make_proj(fde_c_id, 5, "FINAL INTEGRATED PROJECT — End-to-End Enterprise FDE Platform",
                  "Integrate Gateway (MP1) + Pub/Sub Queue (MP2) + RAG Pipeline (MP3) + Telemetry (MP4) into a platform.",
                  "Integrate Projects 01-04 into a complete production enterprise system.",
                  "Build EnterpriseFDEPlatform orchestrating Gateway -> Queue -> RAG -> Telemetry -> SLA Monitor.",
                  ["Enterprise FDE Architecture", "Full System SLA", "Distributed Telemetry"],
                  ["Integrate Project 01 Gateway", "Integrate Project 02 Pub/Sub", "Integrate Project 03 & 04 Services", "Enforce 99.9% uptime SLA"],
                  ["Execute end-to-end integration test", "Print system status report"],
                  "Enterprise FDE Platform system execution status.", [], ["Ensure robust exception handling"],
                  "class EnterpriseFDEPlatform:\\n    def execute(self, payload):\\n        print('=== DEDCODE Enterprise FDE Platform Active ===')\\n", 1, 9, 10)
    ])

    # 4. PYTHON PROGRAMMING PROJECTS
    py_c_id = course_ids["python"]
    projects_list.extend([
        make_proj(py_c_id, 1, "Mini Project 01 — Console Utilities & Logic Evaluator",
                  "Combine concepts from Module 01 & 02. Build an interactive CLI logic evaluator and primitive type validator.",
                  "Master Python primitives, if-else logic, and loop iterations.",
                  "Build evaluate_input(user_str) to validate numeric strings and compute statistics.",
                  ["Python Primitives", "Control Flow", "Input Validation"],
                  ["Parse input strings", "Validate integer/float types", "Compute sum, average, min, max"],
                  ["Loop through input items", "Apply try-except conversion", "Return statistics dict"],
                  "Dictionary of summary statistics.", [], ["Use try float()"],
                  "def evaluate_input(raw_input):\\n    pass\\n", 0, 1, 2),

        make_proj(py_c_id, 2, "Mini Project 02 — Modular Functional Engine & Data Structures",
                  "Combine concepts from Module 03 & 04. Extend Project 01 with list comprehensions, dicts, and sets.",
                  "Extend Project 01 validator into a modular functional data processing engine.",
                  "Build DataStructureEngine that processes complex lists of dicts using lambda functions.",
                  ["Functions & Scope", "Data Structures", "List Comprehensions"],
                  ["Reuse Project 01 validator", "Transform lists using map/filter", "Return unique set of keys"],
                  ["Accept list of dicts", "Apply list comprehension filter", "Output grouped dict"],
                  "Filtered dictionary data structure.", [], ["Use dict comprehensions"],
                  "class DataStructureEngine:\\n    def process_records(self, records):\\n        pass\\n", 0, 3, 4),

        make_proj(py_c_id, 3, "Mini Project 03 — Object-Oriented Software Package",
                  "Combine concepts from Module 05 & 06. Extend Project 02 by encapsulating functions into OOP classes.",
                  "Convert Project 02 functional methods into clean Object-Oriented Python classes.",
                  "Build BaseDataProcessor and child class AnalyticsProcessor with magic methods.",
                  ["OOP Classes & Objects", "Inheritance & Polymorphism", "Dunder Methods"],
                  ["Define BaseDataProcessor class", "Implement __init__, __str__, __len__", "Create inherited AnalyticsProcessor class"],
                  ["Create parent class", "Override methods in child", "Test polymorphism"],
                  "Instantiated OOP objects with working methods.", [], ["Use super().__init__()"],
                  "class BaseDataProcessor:\\n    def __init__(self, data):\\n        self.data = data\\n\\nclass AnalyticsProcessor(BaseDataProcessor):\\n    def analyze(self):\\n        pass\\n", 0, 5, 6),

        make_proj(py_c_id, 4, "Mini Project 04 — REST API Client & File Data Persistence",
                  "Combine concepts from Module 07 & 08. Extend Project 03 with HTTP requests, JSON file storage, and pytest.",
                  "Add file persistence and REST API requests to Project 03 OOP classes with error handling.",
                  "Build APIClientStorage fetching online JSON data and saving to local disk with try-except blocks.",
                  ["REST API Requests", "JSON File Persistence", "Try-Except Handling"],
                  ["Fetch data using requests library", "Persist JSON response to file", "Handle HTTP errors and write pytest tests"],
                  ["Make requests.get() call", "Catch RequestException", "Write data to json file"],
                  "JSON file persisted to disk and HTTP status code.", [], ["Use with open()"],
                  "import json\\nimport requests\\n\\nclass APIClientStorage:\\n    def fetch_and_save(self, url, filename):\\n        pass\\n", 0, 7, 8),

        make_proj(py_c_id, 5, "FINAL INTEGRATED PROJECT — End-to-End Python Software Application",
                  "Integrate Evaluator (MP1) + Functional Engine (MP2) + OOP Package (MP3) + API/Storage (MP4) into an app.",
                  "Integrate Projects 01-04 into a production Python software application.",
                  "Build PythonCapstoneApplication orchestrating CLI -> Processing -> OOP -> API -> Storage.",
                  ["End-to-End Python Application", "Generators & Decorators", "Context Managers"],
                  ["Integrate Project 01 Evaluator", "Integrate Project 02 Engine", "Integrate Project 03 & 04 Modules", "Decorate methods with timer"],
                  ["Create main application class", "Run end-to-end workflow", "Log completion summary"],
                  "Complete execution report and saved output JSON file.", [], ["Use @timing_decorator"],
                  "class PythonCapstoneApplication:\\n    def run(self):\\n        print('=== DEDCODE Python Capstone Application Complete ===')\\n", 1, 9, 10)
    ])

    for p in projects_list:
        cursor.execute("""
        INSERT INTO projects (
            course_id, project_number, title, description, objective, what_to_build,
            concepts_used_json, requirements_json, tasks_json, expected_output,
            test_cases_json, hints_json, starter_code, is_final,
            prereq_module_index_1, prereq_module_index_2, unlocked_after_module_index
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
        """, p)

    conn.commit()
    conn.close()
    print("ALL 4 COURSES (40 Modules & 20 Interconnected Projects) seeded successfully!")

if __name__ == "__main__":
    seed_demo_data()
'''

with open("backend/seed.py", "w", encoding="utf-8") as f:
    f.write(seed_builder_code)

print("backend/seed.py updated successfully.")
