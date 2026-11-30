# Generate seed.py cleanly with exact 9-tuple per course module

with open("backend/seed.py", "w", encoding="utf-8") as f:
    f.write('''import sqlite3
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

    init_db()

    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()

    print("Seeding Admin User...")
    cursor.execute("""
    INSERT OR IGNORE INTO users (email, password_hash, name, role, streak_days)
    VALUES (?, ?, ?, 'ADMIN', 0)
    """, ("admin@dedcode.ai", hash_pw("admin123"), "DEDCODE System Admin"))

    print("Seeding 4 Core Courses with Metadata...")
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

    # BUILD ALL 40 MODULE TUPLES (12 FIELDS EACH)
    def create_10_mods(prefix, titles_and_questions):
        res = []
        for i, (m_title, m_desc, yt_id, prof, inst, dur, trans, content, questions) in enumerate(titles_and_questions, start=1):
            slug = f"{prefix}-m{i:02d}" if prefix != "aml" else f"m{i:02d}"
            res.append(make_mod(
                slug, f"Module {i:02d} — {m_title}", m_desc, i,
                yt_id, prof, inst, "NPTEL", dur, trans, content, questions
            ))
        return res

    # 1. AML MODULES (10)
    aml_raw = [
        ("Python for Machine Learning", "Python scientific stack overview and memory optimization.", "gkJ8V2M4Wc0", "Dr. B. Ravindran", "IIT Madras", "28:15", "Lecture transcript covering NumPy memory layout.",
         "### Overview\\nMaster Python scientific computing with NumPy and memory alignment.\\n\\n### Key Concepts\\n- Contiguous C-Style Memory Allocation\\n- SIMD Vectorized Execution\\n- Zero-Copy Slicing\\n\\n### Code Example\\n```python\\nimport numpy as np\\nX = np.array([[1.0, 2.0], [3.0, 4.0]])\\nprint(X * 2.5)\\n```\\n\\n### Key Takeaways\\nVectorized operations run up to 100x faster than standard Python loops.",
         [{"id": 1, "question": "What is the main memory advantage of NumPy arrays over standard Python lists?", "options": ["Dynamic typing", "Contiguous C-style memory allocation", "Automatic garbage collection", "Slower execution"], "answer": "Contiguous C-style memory allocation", "explanation": "NumPy arrays store elements in continuous memory blocks enabling CPU SIMD vectorization."},
          {"id": 2, "question": "What is returned when creating an array slice `sub = arr[1:3]` in NumPy?", "options": ["A deep copy", "A zero-copy view of memory", "An empty tuple", "A Python list"], "answer": "A zero-copy view of memory", "explanation": "NumPy array slices return zero-copy views into the existing memory buffer."},
          {"id": 3, "question": "Which parameter sets element data type in `np.array()`?", "options": ["type=", "dtype=", "kind=", "format="], "answer": "dtype=", "explanation": "The dtype parameter specifies types like float64 or int32."}]),

        ("Data Preparation & Vectorization", "Handling missing data and scaling.", "r-uOLxNrNk8", "Prof. Andrew Ng", "IIT Madras / Stanford Co-Op", "32:40", "Data preparation covering imputation and scaling.",
         "### Overview\\nLearn data cleaning, missing value imputation, and feature scaling.\\n\\n### Key Concepts\\n- Mean/Median Imputation\\n- StandardScaler Z-score: (x - mean) / std\\n- MinMaxScaler: (x - min) / (max - min)\\n\\n### Code Example\\n```python\\nfrom sklearn.preprocessing import StandardScaler\\nscaler = StandardScaler()\\nX_scaled = scaler.fit_transform(X)\\n```\\n\\n### Key Takeaways\\nAlways fit scalers strictly on training data to prevent data leakage.",
         [{"id": 1, "question": "Why is StandardScaler preferred over MinMaxScaler when features contain outliers?", "options": ["MinMaxScaler handles outliers better", "StandardScaler bounds values strictly between 0 and 1", "StandardScaler uses mean and standard deviation, avoiding outlier compression", "They perform identically"], "answer": "StandardScaler uses mean and standard deviation, avoiding outlier compression", "explanation": "MinMaxScaler compresses inliers into a tiny range if extreme outliers exist."},
          {"id": 2, "question": "What formula defines Z-score standardization?", "options": ["(x - min) / (max - min)", "(x - mean) / std", "x / max", "log(x + 1)"], "answer": "(x - mean) / std", "explanation": "Z-score standardization subtracts mean and divides by standard deviation."},
          {"id": 3, "question": "When should fit() be called on a scaler to avoid data leakage?", "options": ["On train and test data together", "Only on training data", "Only on test data", "After deployment"], "answer": "Only on training data", "explanation": "Scalers must be fit strictly on training data to avoid leaking test set statistics."}]),

        ("Exploratory Data Analysis (EDA)", "Data distributions, correlation matrices, and outlier detection.", "E5m4s-pPz8E", "Prof. Deepa Gupta", "IIT Madras", "29:50", "Exploratory Data Analysis techniques.",
         "### Overview\\nPerform statistical profiling and outlier detection prior to model fitting.\\n\\n### Key Concepts\\n- Pearson Correlation [-1, 1]\\n- IQR Outlier Boundaries\\n- Multicollinearity Identification\\n\\n### Code Example\\n```python\\nimport pandas as pd\\ncorr = df.corr(numeric_only=True)\\n```\\n\\n### Key Takeaways\\nIdentify collinear predictors to simplify linear model convergence.",
         [{"id": 1, "question": "What does a Pearson correlation coefficient of -0.85 indicate between two variables?", "options": ["Strong positive correlation", "Strong negative linear relationship", "No relationship", "Categorical dependence"], "answer": "Strong negative linear relationship", "explanation": "A coefficient close to -1 represents a strong inverse linear correlation."},
          {"id": 2, "question": "How is Interquartile Range (IQR) calculated?", "options": ["Q3 - Q1", "Q3 + Q1", "Mean - Median", "Max - Min"], "answer": "Q3 - Q1", "explanation": "IQR is the difference between 75th percentile (Q3) and 25th percentile (Q1)."},
          {"id": 3, "question": "Which summary metric is most resistant to extreme numerical outliers?", "options": ["Mean", "Median", "Standard Deviation", "Variance"], "answer": "Median", "explanation": "Median is the 50th percentile and is not distorted by extreme values."}]),

        ("Feature Engineering", "One-hot encoding, feature extraction, and PCA.", "3e2p-Z5z2Xg", "Dr. B. Ravindran", "IIT Madras", "31:10", "Feature engineering techniques.",
         "### Overview\\nTransform raw variables into predictive matrix features.\\n\\n### Key Concepts\\n- One-Hot Categorical Encoding\\n- Polynomial Feature Expansion\\n- Principal Component Analysis (PCA)\\n\\n### Code Example\\n```python\\nimport pandas as pd\\ndf_encoded = pd.get_dummies(df, columns=['category'])\\n```\\n\\n### Key Takeaways\\nDrop one dummy variable column in linear regression to avoid multicollinearity.",
         [{"id": 1, "question": "Why drop one dummy column during One-Hot Encoding for Linear Regression?", "options": ["To save memory", "To prevent perfect multicollinearity (dummy variable trap)", "To speed up gradient descent", "It is required for decision trees"], "answer": "To prevent perfect multicollinearity (dummy variable trap)", "explanation": "Retaining all one-hot columns causes perfect linear correlation among features."},
          {"id": 2, "question": "What is the primary goal of PCA?", "options": ["Increase features", "Project data onto orthogonal axes maximizing variance", "Encode strings to integers", "Handle NaNs"], "answer": "Project data onto orthogonal axes maximizing variance", "explanation": "PCA projects feature space onto orthogonal components capturing maximum variance."},
          {"id": 3, "question": "Polynomial features of degree 2 for features (A, B) generates which interaction term?", "options": ["A / B", "A * B", "A + B", "log(A)"], "answer": "A * B", "explanation": "Degree 2 polynomial expansion produces cross-interaction term A*B."}]),

        ("Regression Algorithms", "Linear Regression, Cost functions, and Regularization.", "zM4VZR0px8E", "Prof. Sukhendu Das", "IIT Madras", "35:20", "Fitting continuous models with linear regression.",
         "### Overview\\nFit continuous target values using linear estimators and regularization penalties.\\n\\n### Key Concepts\\n- Mean Squared Error (MSE) Loss\\n- L1 Lasso Regularization (Sparsity)\\n- L2 Ridge Regularization (Weight Shrinkage)\\n\\n### Code Example\\n```python\\nfrom sklearn.linear_model import Ridge, Lasso\\nmodel = Ridge(alpha=1.0)\\nmodel.fit(X_train, y_train)\\n```\\n\\n### Key Takeaways\\nL1 Lasso forces zero coefficients for feature selection; L2 Ridge shrinks weights smoothly.",
         [{"id": 1, "question": "Which regularization technique can drive feature coefficients exactly to zero?", "options": ["L2 Ridge", "L1 Lasso", "OLS", "ElasticNet with L1=0"], "answer": "L1 Lasso", "explanation": "L1 Lasso penalizes absolute weight magnitudes, zeroing redundant coefficients."},
          {"id": 2, "question": "What cost function is minimized in Ordinary Least Squares Linear Regression?", "options": ["Binary Cross-Entropy", "Mean Squared Error (MSE)", "Hinge Loss", "KL Divergence"], "answer": "Mean Squared Error (MSE)", "explanation": "OLS regression minimizes the mean of squared residual errors."},
          {"id": 3, "question": "What occurs if Gradient Descent learning rate alpha is set excessively high?", "options": ["Immediate convergence", "Gradient descent may overshoot the minimum and diverge", "Loss goes to zero", "Weights freeze"], "answer": "Gradient descent may overshoot the minimum and diverge", "explanation": "Large learning rates cause step sizes to jump past local minima."}]),

        ("Classification Algorithms", "Logistic Regression, Decision Trees, and Random Forests.", "4b5d3muPQjU", "Dr. B. Ravindran", "IIT Madras", "34:00", "Constructing classification decision boundaries.",
         "### Overview\\nBuild classifiers using logistic probabilities, tree splits, and ensemble bagging.\\n\\n### Key Concepts\\n- Sigmoid Function: 1 / (1 + e^-z)\\n- Gini Impurity & Split Evaluation\\n- Random Forest Bootstrap Aggregation (Bagging)\\n\\n### Code Example\\n```python\\nfrom sklearn.ensemble import RandomForestClassifier\\nclf = RandomForestClassifier(n_estimators=100)\\nclf.fit(X_train, y_train)\\n```\\n\\n### Key Takeaways\\nRandom Forests reduce individual tree variance by sampling subsets of data and features.",
         [{"id": 1, "question": "What is the output range of the Sigmoid activation function?", "options": ["[-1, 1]", "[0, 1]", "[-inf, +inf]", "[0, +inf]"], "answer": "[0, 1]", "explanation": "Sigmoid maps any real-valued number into a probability score between 0 and 1."},
          {"id": 2, "question": "Which metric evaluates candidate splits in classification Decision Trees?", "options": ["MSE", "Gini Impurity or Information Gain", "R-squared", "Silhouette Score"], "answer": "Gini Impurity or Information Gain", "explanation": "Decision trees evaluate splits using Gini impurity or entropy."},
          {"id": 3, "question": "How does Random Forest reduce overfitting compared to a single decision tree?", "options": ["By sharing weights", "By bagging data samples and picking random feature subsets", "By linearizing splits", "By removing depth limits"], "answer": "By bagging data samples and picking random feature subsets", "explanation": "Random Forest decorrelates decision trees through bootstrap sampling and feature sub-selection."}]),

        ("Model Evaluation & Metrics", "Confusion Matrix, ROC-AUC, and F1-score.", "0B5eIE_1vpU", "Dr. B. Ravindran", "IIT Madras", "27:45", "Evaluating classifier performance.",
         "### Overview\\nEvaluate model performance using balanced classification metrics beyond raw accuracy.\\n\\n### Key Concepts\\n- Precision: TP / (TP + FP)\\n- Recall: TP / (TP + FN)\\n- F1-Score: 2 * (P * R) / (P + R)\\n- ROC-AUC Diagnostics\\n\\n### Code Example\\n```python\\nfrom sklearn.metrics import classification_report, roc_auc_score\\nprint(classification_report(y_true, y_pred))\\n```\\n\\n### Key Takeaways\\nIn medical screening or fraud detection, prioritize Recall over raw accuracy.",
         [{"id": 1, "question": "In a medical screening test where missing a disease is critical, which metric must be maximized?", "options": ["Precision", "Recall", "Accuracy", "Specificity"], "answer": "Recall", "explanation": "Recall measures the proportion of actual positive cases identified, minimizing false negatives."},
          {"id": 2, "question": "What does an ROC-AUC score of 0.5 indicate?", "options": ["Perfect model", "Performance equal to random guessing", "Overfitting", "100% precision"], "answer": "Performance equal to random guessing", "explanation": "ROC-AUC of 0.5 means the model performs no better than random guessing."},
          {"id": 3, "question": "What is the formula for the F1-Score?", "options": ["(Precision + Recall)/2", "2 * (Precision * Recall) / (Precision + Recall)", "TP / (TP + FP)", "TN / (TN + FP)"], "answer": "2 * (Precision * Recall) / (Precision + Recall)", "explanation": "F1-score is the harmonic mean of Precision and Recall."}]),

        ("Model Selection & Hyperparameter Tuning", "GridSearchCV and K-Fold cross-validation.", "HdlDYng8g9s", "Prof. Deepa Gupta", "IIT Madras", "30:15", "Hyperparameter space exploration.",
         "### Overview\\nSystematically tune estimator hyperparameters using cross-validation loops.\\n\\n### Key Concepts\\n- K-Fold Cross-Validation\\n- GridSearchCV vs. RandomizedSearchCV\\n- Preventing Pipeline Data Leakage\\n\\n### Code Example\\n```python\\nfrom sklearn.model_selection import GridSearchCV\\ngrid = GridSearchCV(estimator, param_grid, cv=5)\\n```\\n\\n### Key Takeaways\\nUse Scikit-Learn Pipelines so data scalers re-fit inside each CV fold.",
         [{"id": 1, "question": "What is the main advantage of K-Fold cross-validation over a single train/test split?", "options": ["Faster training", "Provides a robust, low-variance estimate of generalization performance", "Eliminates parameters", "Guarantees 100% score"], "answer": "Provides a robust, low-variance estimate of generalization performance", "explanation": "Averaging performance across K folds reduces evaluation variance."},
          {"id": 2, "question": "How does RandomizedSearchCV differ from GridSearchCV?", "options": ["Checks all combinations", "Samples a fixed number of parameter combinations randomly", "Does not use CV", "Only works on regression"], "answer": "Samples a fixed number of parameter combinations randomly", "explanation": "RandomizedSearchCV samples random parameters from distributions, making it faster for large search spaces."},
          {"id": 3, "question": "Why must feature scaling be performed inside CV folds?", "options": ["To avoid data leakage from validation folds into training folds", "It speeds up Python", "It changes data types", "Scikit-Learn requires it"], "answer": "To avoid data leakage from validation folds into training folds", "explanation": "Computing global mean/std over the entire dataset leaks validation fold statistics into training folds."}]),

        ("Deployment & API Serving", "Exporting models and FastAPI microservices.", "tLKKmouUams", "IIT NPTEL System Team", "IIT Madras", "33:00", "Exporting models and serving RESTful endpoints.",
         "### Overview\\nDeploy machine learning models into production using FastAPI microservices and Docker.\\n\\n### Key Concepts\\n- Model Serialization (Joblib / ONNX)\\n- FastAPI REST Inference Service\\n- Docker OCI Containerization\\n\\n### Code Example\\n```python\\nimport joblib\\nfrom fastapi import FastAPI\\napp = FastAPI()\\nmodel = joblib.load('model.pkl')\\n```\\n\\n### Key Takeaways\\nUse Joblib for Scikit-Learn models and ONNX for cross-platform neural network deployments.",
         [{"id": 1, "question": "Which Python library is optimized for serializing Scikit-Learn models with NumPy arrays?", "options": ["pickle", "joblib", "json", "csv"], "answer": "joblib", "explanation": "Joblib is optimized for serializing large internal NumPy array buffers efficiently."},
          {"id": 2, "question": "What is the role of FastAPI Pydantic schema models in inference endpoints?", "options": ["Train weights", "Validate and sanitize incoming HTTP request payloads", "Database indexing", "GPU acceleration"], "answer": "Validate and sanitize incoming HTTP request payloads", "explanation": "Pydantic models validate input JSON schema, casting types and enforcing constraints."},
          {"id": 3, "question": "What benefit does exporting models to ONNX format provide?", "options": ["Cross-platform compatibility and language-agnostic deployment", "Zero CPU usage", "Removes REST APIs", "Automatic labeling"], "answer": "Cross-platform compatibility and language-agnostic deployment", "explanation": "ONNX provides a standardized graph model format executable across languages and runtimes."}]),

        ("End-to-End Machine Learning", "Full production pipeline orchestration and drift monitoring.", "aircAruvnKk", "Dr. B. Ravindran", "IIT Madras", "36:40", "Full production machine learning lifecycle orchestration.",
         "### Overview\\nOrchestrate full production machine learning lifecycles with data drift detection and automated retraining.\\n\\n### Key Concepts\\n- Production Pipeline Orchestration\\n- Data & Concept Drift Monitoring\\n- MLOps CI/CD Deployment Gates\\n\\n### Code Example\\n```python\\ndef check_drift(train_mean, prod_mean):\\n    shift = abs(train_mean - prod_mean) / train_mean\\n    return shift > 0.15\\n```\\n\\n### Key Takeaways\\nProduction model metrics degrade as real-world distributions shift; continuous monitoring is mandatory.",
         [{"id": 1, "question": "What is 'Data Drift' in production ML systems?", "options": ["Server crash", "Statistical shift in incoming production feature distributions vs training data", "Deleting test data", "Slow network"], "answer": "Statistical shift in incoming production feature distributions vs training data", "explanation": "Data drift occurs when production input feature distributions shift over time, degrading model accuracy."},
          {"id": 2, "question": "What is the primary function of CI/CD pipelines in MLOps?", "options": ["Write code automatically", "Automate testing, model evaluation against benchmarks, and safe deployments", "Delete raw data", "Replace developers"], "answer": "Automate testing, model evaluation against benchmarks, and safe deployments", "explanation": "CI/CD automates code testing, benchmark validation, and zero-downtime container deployments."},
          {"id": 3, "question": "What action should an MLOps pipeline trigger when severe concept drift occurs?", "options": ["Ignore shift", "Trigger data re-labeling and pipeline retraining", "Increase RAM", "Clear logs"], "answer": "Trigger data re-labeling and pipeline retraining", "explanation": "Concept drift requires updating training datasets with recent data and retraining model estimators."}])
    ]

    # 2. DATA SCIENCE MODULES (10)
    ds_data = [
        ("Data Science Foundations", "Introduction to data science methodology and life cycle.", "ua-CiDNNj3U", "IIT Madras Data Science Team", "IIT Madras", "26:10", "Overview of data science workflows.",
         "### Overview\\nMaster Data Science methodology.\\n\\n### Key Concepts\\n- Business Problem Definition\\n- Hypothesis Formulation",
         [{"id": 1, "question": "What is the first step in the standard Data Science lifecycle?", "options": ["Model Training", "Problem Discovery & Business Understanding", "Hyperparameter Tuning", "Deployment"], "answer": "Problem Discovery & Business Understanding", "explanation": "Define business goals first."},
          {"id": 2, "question": "Which phase follows Exploratory Data Analysis?", "options": ["Data Ingestion", "Feature Engineering & Modeling", "Problem Framing", "Project Archival"], "answer": "Feature Engineering & Modeling", "explanation": "Feature engineering follows EDA."},
          {"id": 3, "question": "What distinguishes Data Science from traditional SQL reporting?", "options": ["Data Science does not use databases", "Data Science applies predictive modeling and statistical inference", "SQL reporting is faster", "They are identical"], "answer": "Data Science applies predictive modeling and statistical inference", "explanation": "Data Science applies predictive modeling."}]),

        ("Python for Data Analysis", "Core Python data structures and list comprehensions.", "rfscVS0vtbw", "NPTEL Data Science Series", "IIT Madras", "30:45", "Using Python for analytical processing.",
         "### Overview\\nUse list comprehensions and lambdas.\\n\\n### Key Concepts\\n- List Comprehensions\\n- Lambda Functions",
         [{"id": 1, "question": "What is the benefit of list comprehensions in Python?", "options": ["Slower execution", "Concise syntax and faster iteration", "Automatic DB connection", "Static typing"], "answer": "Concise syntax and faster iteration", "explanation": "List comprehensions offer concise iteration."},
          {"id": 2, "question": "What does `map(lambda x: x*2, [1, 2, 3])` produce?", "options": ["[1, 2, 3]", "[2, 4, 6]", "6", "[1, 4, 9]"], "answer": "[2, 4, 6]", "explanation": "The lambda doubles each item."},
          {"id": 3, "question": "Which built-in module handles JSON parsing?", "options": ["json", "sys", "os", "re"], "answer": "json", "explanation": "The json module handles JSON data."}]),

        ("NumPy & Pandas DataFrames", "Tabular data manipulation and grouping.", "vmEHCJofslg", "Prof. Deepa Gupta", "IIT Madras", "34:20", "Mastering Pandas DataFrames.",
         "### Overview\\nMaster Pandas DataFrames and indexing.\\n\\n### Key Concepts\\n- `.loc` vs `.iloc`\\n- GroupBy Aggregations",
         [{"id": 1, "question": "What is the difference between `.loc[]` and `.iloc[]`?", "options": [".loc uses integer positions", ".loc uses labels/booleans, .iloc uses integer positions", "They are identical", ".loc is for lists"], "answer": ".loc uses labels/booleans, .iloc uses integer positions", "explanation": ".loc indexes by labels/booleans, .iloc by integer indices."},
          {"id": 2, "question": "What Pandas method groups data for aggregates?", "options": ["df.groupby()", "df.aggregate()", "df.sort()", "df.pivot()"], "answer": "df.groupby()", "explanation": "df.groupby() splits data into aggregate groups."},
          {"id": 3, "question": "Which method merges DataFrames on key columns?", "options": ["df.merge()", "df.concat()", "df.append()", "df.join_list()"], "answer": "df.merge()", "explanation": "pd.merge() combines DataFrames."}]),

        ("Data Cleaning & Quality Control", "Handling missing values and duplicate records.", "bDhvqn3lKEY", "IIT Madras NPTEL", "IIT Madras", "28:50", "Data wrangling strategies for dirty data.",
         "### Overview\\nClean missing values and remove duplicates.\\n\\n### Key Concepts\\n- `drop_duplicates()`\\n- `fillna()`",
         [{"id": 1, "question": "Which method removes duplicate rows from a DataFrame?", "options": ["df.drop_duplicates()", "df.remove_same()", "df.unique_only()", "df.clean_rows()"], "answer": "df.drop_duplicates()", "explanation": "drop_duplicates() removes duplicate rows."},
          {"id": 2, "question": "What does `df.fillna(0)` do?", "options": ["Deletes rows", "Replaces NaN missing values with 0", "Resets index", "Fills zero with mean"], "answer": "Replaces NaN missing values with 0", "explanation": "fillna(0) replaces missing NaNs with 0."},
          {"id": 3, "question": "Which function converts strings to Timestamp objects?", "options": ["pd.to_datetime()", "pd.parse_date()", "pd.as_time()", "pd.make_date()"], "answer": "pd.to_datetime()", "explanation": "pd.to_datetime() parses string columns into Timestamp data types."}]),

        ("Exploratory Data Analysis (EDA)", "Descriptive statistics and correlation profiling.", "xi0vzSZgL0Q", "Prof. Andrew Ng", "Stanford / NPTEL", "31:15", "Statistical summary metrics.",
         "### Overview\\nAnalyze dataset statistical summary metrics.\\n\\n### Key Concepts\\n- `df.describe()`\\n- Skewness",
         [{"id": 1, "question": "What method returns count, mean, std, min, and max for a DataFrame?", "options": ["df.describe()", "df.info()", "df.summary()", "df.stats()"], "answer": "df.describe()", "explanation": "df.describe() generates summary statistics."},
          {"id": 2, "question": "What does positive skewness indicate about a distribution?", "options": ["Tail extends to the right (higher values)", "Tail extends to the left", "Symmetric bell curve", "Flat distribution"], "answer": "Tail extends to the right (higher values)", "explanation": "Positive skewness means the tail extends rightward."},
          {"id": 3, "question": "Which metric measures directional linear relationship between variables?", "options": ["Covariance", "Median", "Mode", "Range"], "answer": "Covariance", "explanation": "Covariance indicates directional relationship."}]),

        ("Data Visualization", "Creating charts and heatmaps with Seaborn.", "a9UrKTVEeZA", "IIT Madras Graphics Team", "IIT Madras", "29:30", "Visual data storytelling.",
         "### Overview\\nCreate visual plots using Seaborn.\\n\\n### Key Concepts\\n- Histograms & Heatmaps\\n- Pairplots",
         [{"id": 1, "question": "Which Seaborn function displays pairwise scatter plots for all numeric columns?", "options": ["sns.pairplot()", "sns.heatmap()", "sns.boxplot()", "sns.lineplot()"], "answer": "sns.pairplot()", "explanation": "sns.pairplot() renders pairwise scatter plots."},
          {"id": 2, "question": "Which plot is ideal for showing medians and quartiles?", "options": ["Boxplot", "Pie chart", "Line chart", "Word cloud"], "answer": "Boxplot", "explanation": "Boxplots display median, Q1, and Q3."},
          {"id": 3, "question": "What parameter in Seaborn heatmaps shows numeric values inside cells?", "options": ["annot=True", "values=True", "labels=True", "show_num=True"], "answer": "annot=True", "explanation": "annot=True annotates heatmap cells with numerical text."}]),

        ("Statistics for Data Science", "Probability distributions and hypothesis testing.", "Vfo5le260yo", "Dr. B. Ravindran", "IIT Madras", "35:10", "Applied inferential statistics.",
         "### Overview\\nPerform hypothesis testing and p-value evaluation.\\n\\n### Key Concepts\\n- Null vs Alternative Hypothesis\\n- p-Value Evaluation",
         [{"id": 1, "question": "If p-value = 0.02 and alpha = 0.05, what is the conclusion?", "options": ["Reject Null Hypothesis", "Fail to reject Null Hypothesis", "Accept Null as 100% true", "Test invalid"], "answer": "Reject Null Hypothesis", "explanation": "When p-value < alpha, reject the Null Hypothesis."},
          {"id": 2, "question": "What does the Central Limit Theorem state?", "options": ["Sample means approximate a Normal distribution as sample size increases", "All datasets are normal", "Sample size must equal 100", "Variance equals mean"], "answer": "Sample means approximate a Normal distribution as sample size increases", "explanation": "CLT states sample means approximate a Gaussian distribution for large N."},
          {"id": 3, "question": "Which test compares means across 3+ independent groups?", "options": ["ANOVA", "Paired T-test", "Z-test", "Chi-Square Test"], "answer": "ANOVA", "explanation": "ANOVA compares means across 3+ groups."}]),

        ("SQL for Data Analytics", "Relational database querying and window functions.", "HXV3zeQKqGY", "IIT Madras CS", "IIT Madras", "33:40", "Writing relational SQL queries.",
         "### Overview\\nExecute relational SQL joins and window functions.\\n\\n### Key Concepts\\n- GROUP BY & HAVING\\n- `ROW_NUMBER() OVER (...)`",
         [{"id": 1, "question": "What SQL clause filters aggregated group results after GROUP BY?", "options": ["HAVING", "WHERE", "ORDER BY", "FILTER"], "answer": "HAVING", "explanation": "HAVING filters aggregated group rows."},
          {"id": 2, "question": "Which SQL window function assigns sequential integers to partition rows?", "options": ["ROW_NUMBER()", "COUNT()", "SUM()", "DENSE_RANK()"], "answer": "ROW_NUMBER()", "explanation": "ROW_NUMBER() assigns sequential integers."},
          {"id": 3, "question": "What does LEFT JOIN return when no match exists in the right table?", "options": ["NULL values for right table columns", "Row is omitted", "Error thrown", "Zero"], "answer": "NULL values for right table columns", "explanation": "LEFT JOIN fills unmatched right columns with NULL."}]),

        ("Data Storytelling & Dashboards", "Translating analytical findings into executive insights.", "yZTB-F-Z_08", "NPTEL Data Analytics", "IIT Madras", "27:50", "Communicating data insights.",
         "### Overview\\nDesign executive dashboards.\\n\\n### Key Concepts\\n- Key Performance Indicators (KPIs)\\n- Data Storytelling",
         [{"id": 1, "question": "What is the primary goal of data storytelling?", "options": ["Show raw tables", "Translate complex data into actionable business insights", "Maximize colors", "Hide negative metrics"], "answer": "Translate complex data into actionable business insights", "explanation": "Data storytelling translates data into business actions."},
          {"id": 2, "question": "Which chart type is best for trends over continuous time?", "options": ["Line Chart", "Pie Chart", "Scatter Plot", "Treemap"], "answer": "Line Chart", "explanation": "Line charts effectively display continuous time series trends."},
          {"id": 3, "question": "What is a Key Performance Indicator (KPI)?", "options": ["A quantifiable metric measuring progress toward critical business goals", "A random DB column", "A Python function", "A SQL keyword"], "answer": "A quantifiable metric measuring progress toward critical business goals", "explanation": "KPIs track strategic outcome metrics."}]),

        ("End-to-End Data Science Project", "Complete data science case study.", "Wqmtf9SACag", "IIT Madras Capstone Team", "IIT Madras", "38:00", "Executing an end-to-end data science capstone project.",
         "### Overview\\nExecute a complete data science capstone project.\\n\\n### Key Concepts\\n- Data Science Pipeline\\n- Executive Reporting",
         [{"id": 1, "question": "What document summarizes project findings and recommendations for stakeholders?", "options": ["Executive Analytics Report", "Git log", "Pipfile", "Database schema file"], "answer": "Executive Analytics Report", "explanation": "Executive reports synthesize conclusions for stakeholders."},
          {"id": 2, "question": "Why is reproducibility critical in data science?", "options": ["To ensure analysis can be audited and verified independently", "To make files larger", "It is optional", "To hide code"], "answer": "To ensure analysis can be audited and verified independently", "explanation": "Reproducibility ensures peer validation and auditability."},
          {"id": 3, "question": "What final check should be performed before delivering conclusions?", "options": ["Verify data integrity, check assumptions, and validate model edge cases", "Delete plots", "Rename files", "Uninstall packages"], "answer": "Verify data integrity, check assumptions, and validate model edge cases", "explanation": "Validating data integrity prevents erroneous recommendations."}])
    ]

    # 3. FORWARD DEPLOYED ENGINEERING MODULES (10)
    fde_data = [
        ("FDE Foundations & Customer Systems", "Role of Forward Deployed Engineers.", "Sxxw3q6cu84", "IIT Madras Distributed Systems", "IIT Madras", "31:20", "Role of FDEs in client environments.",
         "### Overview\\nDeploy AI solutions into enterprise customer environments.\\n\\n### Key Concepts\\n- Client Integration\\n- 99.9% Uptime SLAs",
         [{"id": 1, "question": "What distinguishes FDEs from traditional Software Engineers?", "options": ["FDEs only write frontend code", "FDEs deploy and integrate AI solutions directly in client production environments", "FDEs do not code", "FDEs only index DBs"], "answer": "FDEs deploy and integrate AI solutions directly in client production environments", "explanation": "FDEs bridge core models with client environments."},
          {"id": 2, "question": "What is an SLA in enterprise systems?", "options": ["Service Level Agreement defining performance and uptime guarantees", "Single Line Algorithm", "System Load Analysis", "Secret Locking Architecture"], "answer": "Service Level Agreement defining performance and uptime guarantees", "explanation": "SLAs commit systems to performance guarantees."},
          {"id": 3, "question": "Why is client environment isolation important?", "options": ["To enforce data security, privacy, and compliance boundaries", "To slow down setup", "To prevent updates", "It is not important"], "answer": "To enforce data security, privacy, and compliance boundaries", "explanation": "Client isolation guarantees data security."}]),

        ("Problem Discovery & Requirements", "Translating business requirements into specifications.", "y8OnoxKotPQ", "Software Architecture Series", "IIT Madras", "29:00", "System requirement discovery.",
         "### Overview\\nFormulate technical architecture specifications.\\n\\n### Key Concepts\\n- P99 Latency Goals\\n- API Specs",
         [{"id": 1, "question": "What is a non-functional requirement?", "options": ["A broken feature", "A system quality attribute like latency, throughput, or uptime SLA", "A UI button color", "A DB column name"], "answer": "A system quality attribute like latency, throughput, or uptime SLA", "explanation": "Non-functional requirements specify quality attributes."},
          {"id": 2, "question": "What does P99 latency measure?", "options": ["Average latency", "The maximum response time experienced by 99% of requests", "99 requests per second", "Error rate"], "answer": "The maximum response time experienced by 99% of requests", "explanation": "P99 latency means 99% of requests finish faster than this value."},
          {"id": 3, "question": "What artifact specifies request/response data formats between services?", "options": ["API Contract Spec (e.g. OpenAPI/Swagger)", "README file", "CSS file", "Cron schedule"], "answer": "API Contract Spec (e.g. OpenAPI/Swagger)", "explanation": "OpenAPI specs define API data contracts."}]),

        ("System Architecture & Design Patterns", "Designing microservices and pub/sub queues.", "i53Gi_K3o7I", "IIT Madras Engineering", "IIT Madras", "34:50", "Architectural design patterns.",
         "### Overview\\nDesign pub/sub message queues and gateways.\\n\\n### Key Concepts\\n- API Gateways\\n- Event Pub/Sub Queues",
         [{"id": 1, "question": "What pattern decouples service producers from consumers?", "options": ["Publish-Subscribe (Pub/Sub) Messaging Queue", "Monolithic Singlet", "Direct Invocation", "File Copy"], "answer": "Publish-Subscribe (Pub/Sub) Messaging Queue", "explanation": "Pub/Sub decouples event producers from consumers."},
          {"id": 2, "question": "What component distributes incoming HTTP traffic across backend servers?", "options": ["Load Balancer", "Database Index", "Compiler", "Linter"], "answer": "Load Balancer", "explanation": "Load balancers distribute traffic across server instances."},
          {"id": 3, "question": "What is horizontal scaling?", "options": ["Adding RAM to a single machine", "Adding more server instances to a distributed pool", "Refactoring code", "Deleting DB rows"], "answer": "Adding more server instances to a distributed pool", "explanation": "Horizontal scaling adds multiple server instances."}]),

        ("APIs & Systems Integration", "Building REST APIs and gRPC services.", "0sOvCWFmrtA", "FastAPI & REST Engineering", "IIT Madras", "32:10", "Constructing production API interfaces.",
         "### Overview\\nConstruct production REST and gRPC endpoints.\\n\\n### Key Concepts\\n- Bearer Token Auth\\n- HTTP Status Codes",
         [{"id": 1, "question": "Which HTTP status code signifies unauthorized access?", "options": ["200 OK", "401 Unauthorized", "404 Not Found", "500 Server Error"], "answer": "401 Unauthorized", "explanation": "HTTP 401 indicates missing or invalid auth credentials."},
          {"id": 2, "question": "Why is gRPC preferred for internal microservice communication?", "options": ["gRPC uses binary Protocol Buffers over HTTP/2, offering lower latency", "gRPC uses HTML", "gRPC is readable in text editors", "gRPC requires no code"], "answer": "gRPC uses binary Protocol Buffers over HTTP/2, offering lower latency", "explanation": "gRPC uses binary Protobuf for high performance."},
          {"id": 3, "question": "What HTTP header conveys JWT authentication tokens?", "options": ["Authorization: Bearer <token>", "Content-Type", "Accept-Language", "User-Agent"], "answer": "Authorization: Bearer <token>", "explanation": "Authorization headers carry Bearer tokens."}]),

        ("Real-Time Data Pipelines", "Streaming data processing with Kafka.", "R87354-15V4", "Kafka & Streaming Systems", "IIT Madras", "36:00", "Building real-time ETL streaming pipelines.",
         "### Overview\\nProcess continuous streams with Apache Kafka.\\n\\n### Key Concepts\\n- Kafka Topics\\n- Backpressure Handling",
         [{"id": 1, "question": "What handles consumer speed mismatch in streaming pipelines?", "options": ["Backpressure and message queue buffering", "Deleting data", "Hard delays", "Shutting down servers"], "answer": "Backpressure and message queue buffering", "explanation": "Queues buffer bursts while backpressure regulates flow."},
          {"id": 2, "question": "In Apache Kafka, what unit partitions messages for parallel consumption?", "options": ["Topic Partition", "Database Index", "Git Commit", "RAM Sector"], "answer": "Topic Partition", "explanation": "Kafka topics are split into partitions for parallelism."},
          {"id": 3, "question": "What property ensures processing an event multiple times produces identical outcomes?", "options": ["Idempotency", "Concurrency", "Polymorphism", "Inheritance"], "answer": "Idempotency", "explanation": "Idempotence guarantees identical results on retries."}]),

        ("AI / LLM Application Integration", "Integrating LLMs and vector databases into apps.", "Lmy4sm0F6N0", "RAG & Vector DB Integration", "IIT Madras", "33:45", "Production AI integration with RAG.",
         "### Overview\\nBuild Retrieval-Augmented Generation (RAG) pipelines.\\n\\n### Key Concepts\\n- Dense Embedding Vectors\\n- Cosine Similarity Search",
         [{"id": 1, "question": "What does RAG stand for in AI architectures?", "options": ["Retrieval-Augmented Generation", "Random Access Graph", "Realtime API Gateway", "Recursive Array Group"], "answer": "Retrieval-Augmented Generation", "explanation": "RAG fetches relevant document context for LLMs."},
          {"id": 2, "question": "Which metric measures similarity between normalized vector embeddings?", "options": ["Cosine Similarity", "Euclidean Distance", "Pearson correlation", "MAE"], "answer": "Cosine Similarity", "explanation": "Cosine similarity measures vector angle closeness."},
          {"id": 3, "question": "Why use vector databases for LLM applications?", "options": ["To perform fast approximate nearest-neighbor similarity searches on embeddings", "To store SQL tables", "To host CSS files", "To replace compilers"], "answer": "To perform fast approximate nearest-neighbor similarity searches on embeddings", "explanation": "Vector DBs index dense embeddings for fast semantic search."}]),

        ("Deployment & Infrastructure", "Containerization with Docker and Kubernetes.", "fzW7a5Q1n4c", "Docker & Kubernetes Containerization", "IIT Madras", "35:30", "Packaging applications into Docker containers.",
         "### Overview\\nPackage applications into OCI Docker containers.\\n\\n### Key Concepts\\n- Dockerfiles\\n- Kubernetes Pods",
         [{"id": 1, "question": "What instruction defines the base OS image in a Dockerfile?", "options": ["FROM", "RUN", "CMD", "COPY"], "answer": "FROM", "explanation": "FROM specifies the base container image."},
          {"id": 2, "question": "What is the basic execution deployment unit in Kubernetes?", "options": ["Pod", "Cluster", "Node", "Docker Daemon"], "answer": "Pod", "explanation": "A Pod is the smallest deployable compute unit in Kubernetes."},
          {"id": 3, "question": "Why inject database passwords via Secrets rather than baking into Docker images?", "options": ["To prevent credential exposure in public registries", "Docker images cannot store text", "It speeds up builds", "Kubernetes requires it"], "answer": "To prevent credential exposure in public registries", "explanation": "Secrets isolate sensitive keys from image binaries."}]),

        ("Observability, Telemetry & Debugging", "Monitoring application health and logging.", "7B1u8Pcx2H8", "Production System Monitoring", "IIT Madras", "28:40", "Implementing system observability.",
         "### Overview\\nImplement telemetry monitoring with Prometheus.\\n\\n### Key Concepts\\n- Structured JSON Logging\\n- Prometheus Counters",
         [{"id": 1, "question": "Which log format enables automated parsing by log aggregation tools?", "options": ["Structured JSON", "Plain text", "Binary dump", "Word doc"], "answer": "Structured JSON", "explanation": "Structured JSON logs enable instant parsing and indexing."},
          {"id": 2, "question": "Which Prometheus metric type monotonically increases to count events?", "options": ["Counter", "Gauge", "Histogram", "Summary"], "answer": "Counter", "explanation": "Prometheus Counters only increase over time."},
          {"id": 3, "question": "What does distributed tracing track across microservices?", "options": ["The journey of a request as it traverses multiple microservice boundaries", "Disk space", "Commit counts", "CSS speeds"], "answer": "The journey of a request as it traverses multiple microservice boundaries", "explanation": "Distributed tracing tracks requests across service boundaries."}]),

        ("Customer-Facing Engineering & SLAs", "Managing customer integrations and SLAs.", "91uR967CkWg", "Enterprise Production SLA", "IIT Madras", "30:15", "Managing production SLAs.",
         "### Overview\\nMaintain client SLAs with Blue-Green deployments.\\n\\n### Key Concepts\\n- Blue-Green Deployments\\n- Blameless RCAs",
         [{"id": 1, "question": "What is a Blue-Green deployment strategy?", "options": ["Running two identical environments (Blue active, Green staging) and switching traffic", "Deploying on weekends only", "Testing on user laptops", "Deleting old DBs"], "answer": "Running two identical environments (Blue active, Green staging) and switching traffic", "explanation": "Blue-Green deployments eliminate downtime when releasing code."},
          {"id": 2, "question": "What is the main goal of a Blameless Post-Mortem / RCA?", "options": ["Identify systemic flaws to prevent recurrence without assigning individual fault", "Fire the engineer", "Hide incident details", "Blame vendors"], "answer": "Identify systemic flaws to prevent recurrence without assigning individual fault", "explanation": "Blameless RCAs focus on systemic improvements."},
          {"id": 3, "question": "What uptime percentage corresponds to 'three nines' availability?", "options": ["99.9%", "90.0%", "99.0%", "99.999%"], "answer": "99.9%", "explanation": "Three nines availability represents 99.9% uptime."}]),

        ("End-to-End FDE Capstone System", "Building an enterprise AI application end-to-end.", "pTFZFxd4hOI", "IIT Enterprise Capstone", "IIT Madras", "40:00", "Building and deploying a complete FDE capstone platform.",
         "### Overview\\nDeliver an enterprise FDE platform capstone.\\n\\n### Key Concepts\\n- FDE Architecture\\n- SLA Audit",
         [{"id": 1, "question": "What is the final verification step before client sign-off?", "options": ["Production Readiness Audit and SLA Load Testing", "Deleting source code", "Writing raw docs", "Renaming repos"], "answer": "Production Readiness Audit and SLA Load Testing", "explanation": "Production readiness audits verify security, load, and SLA compliance."},
          {"id": 2, "question": "How do telemetry metrics assist FDEs during client onboarding?", "options": ["By providing real-time visibility into integration health, latency, and errors", "They make cloud free", "They eliminate bugs", "They bypass firewalls"], "answer": "By providing real-time visibility into integration health, latency, and errors", "explanation": "Telemetry gives immediate operational visibility."},
          {"id": 3, "question": "Why is idempotency essential in customer-facing background job processors?", "options": ["To ensure duplicate retried jobs do not cause duplicate charges or state corruption", "It makes code faster", "It uses less memory", "Required by Docker"], "answer": "To ensure duplicate retried jobs do not cause duplicate charges or state corruption", "explanation": "Idempotency prevents duplicate state mutations on network retries."}])
    ]

    # 4. PYTHON PROGRAMMING MODULES (10)
    py_data = [
        ("Python Fundamentals", "Python installation, syntax, variables, data types, and basic I/O.", "_uQrJ0TkZlc", "Dr. B. Ravindran", "IIT Madras", "27:30", "Introduction to Python programming.",
         "### Overview\\nMaster core Python syntax and primitives.\\n\\n### Key Concepts\\n- Primitive Data Types\\n- `print()` and `input()`",
         [{"id": 1, "question": "Which of the following data types in Python is immutable?", "options": ["List", "Dictionary", "Tuple", "Set"], "answer": "Tuple", "explanation": "Tuples cannot be modified after creation."},
          {"id": 2, "question": "What is the output of `type(3.14)` in Python?", "options": ["<class 'int'>", "<class 'float'>", "<class 'str'>", "<class 'double'>"], "answer": "<class 'float'>", "explanation": "Floating point numbers belong to class float."},
          {"id": 3, "question": "What does Python's `input()` function return?", "options": ["int", "float", "str", "bool"], "answer": "str", "explanation": "input() captures console input as a string."}]),

        ("Control Flow & Conditionals", "If-else branching, boolean logic, and loops.", "PqFKRqpHrjw", "IIT Python Series", "IIT Madras", "29:15", "Mastering program execution flow.",
         "### Overview\\nControl execution flow using conditionals and loops.\\n\\n### Key Concepts\\n- `if` / `elif` / `else`\\n- `break` and `continue`",
         [{"id": 1, "question": "What list is generated by `list(range(2, 8, 2))`?", "options": ["[2, 4, 6]", "[2, 3, 4, 5, 6, 7, 8]", "[2, 4, 6, 8]", "[4, 6, 8]"], "answer": "[2, 4, 6]", "explanation": "range(2, 8, 2) produces 2, 4, 6."},
          {"id": 2, "question": "What statement immediately terminates an enclosing loop?", "options": ["break", "continue", "pass", "return"], "answer": "break", "explanation": "break terminates the innermost enclosing loop."},
          {"id": 3, "question": "Which value evaluates to Falsy in Python?", "options": ["1", "[1, 2]", "0", "'Hello'"], "answer": "0", "explanation": "Numeric 0, empty string, and None evaluate to Falsy."}]),

        ("Functions & Modular Programming", "Defining functions, parameters, and scope rules.", "9Os0o3wzS_I", "IIT Madras CS", "IIT Madras", "31:00", "Writing reusable functions.",
         "### Overview\\nStructure code into reusable functions.\\n\\n### Key Concepts\\n- `def` Functions\\n- `*args` and `**kwargs`",
         [{"id": 1, "question": "What syntax captures arbitrary keyword arguments?", "options": ["*args", "**kwargs", "&params", "$vars"], "answer": "**kwargs", "explanation": "**kwargs captures arbitrary keyword args as a dict."},
          {"id": 2, "question": "What does a Python function return if no explicit `return` is executed?", "options": ["0", "None", "False", "Empty string"], "answer": "None", "explanation": "Functions return None by default."},
          {"id": 3, "question": "Where are variables declared inside a function body scoped?", "options": ["Global scope", "Local scope within function", "Module scope", "System environment"], "answer": "Local scope within function", "explanation": "Variables declared inside functions belong to local scope."}]),

        ("Python Data Structures", "Lists, Tuples, Dictionaries, and Sets manipulation.", "W8KRzm-Apbo", "Prof. Andrew Ng", "Stanford / NPTEL", "33:20", "Working with composite data structures.",
         "### Overview\\nMaster lists, tuples, dictionaries, and sets.\\n\\n### Key Concepts\\n- List Slicing\\n- Dictionary `.get()`",
         [{"id": 1, "question": "Which data structure guarantees unique, non-duplicate elements?", "options": ["List", "Tuple", "Set", "Dictionary"], "answer": "Set", "explanation": "Sets store unique, non-duplicate elements."},
          {"id": 2, "question": "How do you safely fetch a dictionary key without KeyError?", "options": ["dict[key]", "dict.get(key, default)", "dict.fetch(key)", "dict.find(key)"], "answer": "dict.get(key, default)", "explanation": "dict.get() returns a default value if missing."},
          {"id": 3, "question": "What is the average time complexity for searching a key in a dictionary?", "options": ["O(1)", "O(N)", "O(N log N)", "O(N^2)"], "answer": "O(1)", "explanation": "Dictionary key lookups run in O(1) average time."}]),

        ("Modules, Packages & Virtual Environments", "Organizing Python code into modules and dependencies.", "C-gEQdGVXbk", "IIT NPTEL", "IIT Madras", "26:40", "Creating custom Python modules and venvs.",
         "### Overview\\nIsolate project dependencies using venv.\\n\\n### Key Concepts\\n- `import` Modules\\n- Virtual Environments (`venv`)",
         [{"id": 1, "question": "What is the primary purpose of a Python virtual environment (venv)?", "options": ["Speed up code", "Isolate project dependencies to avoid package version conflicts", "Compile to C++", "Encrypt code"], "answer": "Isolate project dependencies to avoid package version conflicts", "explanation": "Virtual environments isolate package dependencies."},
          {"id": 2, "question": "Which file specifies package dependencies for pip install?", "options": ["requirements.txt", "package.json", "CMakeLists.txt", "Makefile"], "answer": "requirements.txt", "explanation": "requirements.txt lists package dependency names and versions."},
          {"id": 3, "question": "What file marks a folder as a Python package directory?", "options": ["__init__.py", "main.py", "setup.json", "index.py"], "answer": "__init__.py", "explanation": "__init__.py marks a directory as a Python package."}]),

        ("Object-Oriented Programming (OOP)", "Classes, objects, attributes, methods, and inheritance.", "Jeznw_7DlB0", "Dr. B. Ravindran", "IIT Madras", "35:00", "Object-Oriented Programming concepts.",
         "### Overview\\nBuild modular software with classes and inheritance.\\n\\n### Key Concepts\\n- Classes & `__init__`\\n- `self` Instance Reference",
         [{"id": 1, "question": "What parameter references the current instance in Python class methods?", "options": ["this", "self", "cls", "me"], "answer": "self", "explanation": "self references the active instance of the class."},
          {"id": 2, "question": "Which special method initializes instance attributes?", "options": ["__init__", "__new__", "__construct__", "__start__"], "answer": "__init__", "explanation": "__init__ serves as the class constructor method."},
          {"id": 3, "question": "How does a child class invoke a parent method?", "options": ["super().method_name()", "parent().method_name()", "base.method_name()", "this.method_name()"], "answer": "super().method_name()", "explanation": "super() delegates call execution to parent methods."}]),

        ("File Handling & REST API Consumption", "Reading/writing files and requests library.", "4mX0uBBqzzg", "IIT Madras", "IIT Madras", "30:50", "Interacting with disk files and REST APIs.",
         "### Overview\\nRead/write files and make REST HTTP calls.\\n\\n### Key Concepts\\n- `with open(...)` Context Manager\\n- `requests.get()`",
         [{"id": 1, "question": "Why is `with open(...) as f:` preferred for file I/O?", "options": ["It automatically closes the file handle even if exceptions occur", "It encrypts file contents", "It speeds up disk reads", "It deletes temporary files"], "answer": "It automatically closes the file handle even if exceptions occur", "explanation": "Context managers guarantee file closing on exit."},
          {"id": 2, "question": "Which method parses a JSON string into a Python dict?", "options": ["json.loads()", "json.dumps()", "json.write()", "json.parse()"], "answer": "json.loads()", "explanation": "json.loads() deserializes JSON strings into dictionaries."},
          {"id": 3, "question": "Which library is standard for HTTP GET and POST requests in Python?", "options": ["requests", "http_runner", "curl_py", "fetcher"], "answer": "requests", "explanation": "The requests library is the standard Python HTTP client."}]),

        ("Error Handling & Unit Testing", "Try-except exception handling and pytest testing.", "NIWwJbo-9_8", "Python Testing Series", "IIT Madras", "28:30", "Writing resilient Python software.",
         "### Overview\\nCatch exceptions and write automated pytest unit tests.\\n\\n### Key Concepts\\n- `try` / `except` / `finally`\\n- `assert` Statements",
         [{"id": 1, "question": "Which exception block executes code unconditionally regardless of errors?", "options": ["finally", "except", "else", "try"], "answer": "finally", "explanation": "The finally block executes cleanup code unconditionally."},
          {"id": 2, "question": "How do you raise an exception in Python?", "options": ["raise CustomError('msg')", "throw CustomError('msg')", "error CustomError('msg')", "signal CustomError('msg')"], "answer": "raise CustomError('msg')", "explanation": "The raise keyword throws exceptions in Python."},
          {"id": 3, "question": "What Python keyword tests condition truths in pytest unit tests?", "options": ["assert", "verify", "check", "test"], "answer": "assert", "explanation": "assert checks condition truth values in pytest."}]),

        ("Advanced Python Features", "Generators, decorators, and context managers.", "D48i5W8T9fU", "NPTEL Advanced Python", "IIT Madras", "32:15", "Advanced Python paradigms.",
         "### Overview\\nMaster generators, decorators, and context managers.\\n\\n### Key Concepts\\n- `yield` Generator Keyword\\n- `@decorator` Syntax",
         [{"id": 1, "question": "What keyword turns a standard function into a generator iterator?", "options": ["yield", "return", "generate", "stream"], "answer": "yield", "explanation": "yield pauses execution and returns a generator iterator value."},
          {"id": 2, "question": "What is a Python decorator?", "options": ["A function that takes another function and extends its behavior without modifying it", "A CSS style", "A DB wrapper", "A variable type"], "answer": "A function that takes another function and extends its behavior without modifying it", "explanation": "Decorators wrap functions to extend behavior dynamically."},
          {"id": 3, "question": "Which dunder methods are required for custom context managers (`with`)?", "options": ["__enter__ and __exit__", "__init__ and __del__", "__open__ and __close__", "__start__ and __stop__"], "answer": "__enter__ and __exit__", "explanation": "__enter__ and __exit__ hook setup and teardown for context managers."}]),

        ("Python Capstone Project", "Building a complete Python application.", "XGf2Gom65nE", "IIT Python Capstone", "IIT Madras", "36:00", "Designing a complete Python capstone application.",
         "### Overview\\nBuild a standalone Python capstone software application.\\n\\n### Key Concepts\\n- Clean Code Architecture\\n- Single Responsibility Principle",
         [{"id": 1, "question": "What principle recommends keeping modules focused on a single responsibility?", "options": ["Single Responsibility Principle (SRP)", "Global State Principle", "Monolithic Principle", "Duplication Principle"], "answer": "Single Responsibility Principle (SRP)", "explanation": "SRP states a class or module should have only one reason to change."},
          {"id": 2, "question": "What command installs a local Python package in editable mode for dev?", "options": ["pip install -e .", "python build.py", "pip make", "python setup.py run"], "answer": "pip install -e .", "explanation": "pip install -e . installs local packages in editable mode."},
          {"id": 3, "question": "Why include docstrings in Python functions and classes?", "options": ["To provide inline documentation and enable automated doc generation", "To speed up execution", "To pass compiler checks", "Required by Linux"], "answer": "To provide inline documentation and enable automated doc generation", "explanation": "Docstrings document code intent and API contracts."}])
    ]

    mods = {}
    mods["applied-machine-learning"] = aml_data
    mods["data-science"] = create_10_mods("ds", ds_data)
    mods["forward-deployed-engineering"] = create_10_mods("fde", fde_data)
    mods["python"] = create_10_mods("py", py_data)

    print("Seeding Modules, Videos, and Assessments for ALL 4 COURSES (40 Modules total)...")
    for c_slug, mod_list in mods.items():
        c_id = course_ids[c_slug]
        for m in mod_list:
            cursor.execute("""
            INSERT INTO modules (course_id, slug, title, description, order_index, is_unlocked, content)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (c_id, m["slug"], m["title"], m["desc"], m["order"], 1 if m["order"] == 1 else 0, m["content"]))
            m_id = cursor.lastrowid

            canonical_id = get_youtube_video_id(m["yt_id"])
            video_url = f"https://www.youtube.com/watch?v={canonical_id}"
            embed_url = f"https://www.youtube-nocookie.com/embed/{canonical_id}?rel=0&playsinline=1"

            cursor.execute("""
            INSERT INTO videos (module_id, title, provider, video_id, video_url, embed_url, professor, institution, source, duration, transcript, is_embeddable)
            VALUES (?, ?, 'youtube', ?, ?, ?, ?, ?, ?, ?, ?, 1)
            """, (m_id, m["title"], canonical_id, video_url, embed_url, m["prof"], m["inst"], m["src"], m["dur"], m["trans"]))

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
    print("ALL 4 COURSES (40 Modules & 20 Projects) seeded successfully!")

if __name__ == "__main__":
    seed_demo_data()
''')

generate()
