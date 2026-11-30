import json
import os

# Helper to generate module dict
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

# Build full dataset for 40 modules across 4 courses
aml_mods = [
    make_mod(
        "m01", "Module 01 — Python for Machine Learning",
        "Python scientific stack overview, environment setup, and memory optimization.", 1,
        "gkJ8V2M4Wc0", "Dr. B. Ravindran", "IIT Madras", "NPTEL", "28:15",
        "Welcome to Applied Machine Learning. Dr. B. Ravindran introduces the scientific computing stack in Python covering NumPy arrays, vectorized operations, C-style memory layout, and SIMD execution.",
        """### Overview & Learning Objectives
In this module, you will master the fundamentals of Python's scientific computing stack. Standard Python lists store pointers to objects scattered across system RAM. In contrast, NumPy arrays enforce contiguous memory layout, dramatically accelerating numerical matrix computations.

### Key Concepts
1. **Contiguous Memory Layout**: NumPy NDArrays store elements in contiguous byte blocks (C-style or Fortran-style).
2. **SIMD Vectorization**: Single Instruction Multiple Data operations allow CPU vector units to compute 4–16 float operations per clock cycle.
3. **Array Slicing & Strides**: Indexing slices create zero-copy memory views rather than duplicating underlying data.

### Code Example
```python
import numpy as np

# Creating vectorized 2D float array
matrix = np.array([[1.0, 2.0, 3.0], [4.0, 5.0, 6.0]], dtype=np.float64)

# Vectorized element-wise operation (SIMD accelerated)
result = matrix * 2.5 + 1.0
print("Vectorized Output:\\n", result)
print("Memory Strides:", matrix.strides)
```

### Key Takeaways
- Always prefer NumPy vectorized operations over Python `for` loops.
- Use `.copy()` explicitly when modifying slices if you want to avoid mutating the original array.""",
        [
            {
                "id": 1,
                "question": "What is the primary memory advantage of NumPy arrays over standard Python lists?",
                "options": ["Dynamic typing", "Contiguous memory allocation enabling SIMD vectorization", "Automatic garbage collection", "Slower memory lookup"],
                "answer": "Contiguous memory allocation enabling SIMD vectorization",
                "explanation": "NumPy arrays store elements in continuous C-style memory blocks, enabling CPU SIMD hardware acceleration."
            },
            {
                "id": 2,
                "question": "What happens when you create a slice of a NumPy array `sub = arr[1:4]`?",
                "options": ["A deep copy of the data is created", "A zero-copy view of the original memory buffer is returned", "The original array is deleted", "An error is thrown"],
                "answer": "A zero-copy view of the original memory buffer is returned",
                "explanation": "NumPy slices return zero-copy views into existing memory buffers, avoiding unnecessary memory duplication."
            },
            {
                "id": 3,
                "question": "Which parameter in `np.array()` forces a specific floating point precision?",
                "options": ["type=", "dtype=", "precision=", "kind="],
                "answer": "dtype=",
                "explanation": "The `dtype` keyword argument specifies data types such as np.float64 or np.int32."
            }
        ]
    ),
    make_mod(
        "m02", "Module 02 — Data Preparation & Vectorization",
        "Handling missing data, NumPy multidimensional arrays, and scaling.", 2,
        "r-uOLxNrNk8", "Prof. Andrew Ng", "IIT Madras / Stanford Co-Op", "NPTEL", "32:40",
        "Data preparation techniques covering mean/median imputation, StandardScaler, MinMaxScaler, and multidimensional matrix vectorization.",
        """### Overview & Learning Objectives
Data preparation is the foundation of machine learning. Raw data contains missing values, varying feature scales, and outliers. Learn how to standardize features and handle missing data safely.

### Key Concepts
1. **Mean/Median Imputation**: Replacing NaN missing values with column summary statistics.
2. **StandardScaler (Z-Score)**: Transforming features to zero mean and unit variance ($z = (x - \\mu) / \\sigma$).
3. **MinMaxScaler**: Scaling features into a strict $[0, 1]$ interval ($x_{norm} = (x - x_{min}) / (x_{max} - x_{min})$).

### Code Example
```python
import numpy as np

X = np.array([[1.0, 200.0], [2.0, np.nan], [3.0, 400.0]])

# Impute NaN with column mean
col_mean = np.nanmean(X[:, 1])
X[np.isnan(X[:, 1]), 1] = col_mean

# Z-score standardization
mean = np.mean(X, axis=0)
std = np.std(X, axis=0)
X_scaled = (X - mean) / std
print("Standardized Matrix:\\n", X_scaled)
```

### Key Takeaways
- Use `StandardScaler` when features follow a Gaussian distribution or when algorithms use distance metrics (KNN, SVM, Linear Regression).
- Never fit scalers on test data; fit only on training sets to prevent data leakage.""",
        [
            {
                "id": 1,
                "question": "Why is StandardScaler preferred over MinMaxScaler when features contain extreme outliers?",
                "options": ["MinMaxScaler handles outliers better", "StandardScaler bounds values strictly between 0 and 1", "StandardScaler uses mean and standard deviation, avoiding outlier compression", "They perform identically"],
                "answer": "StandardScaler uses mean and standard deviation, avoiding outlier compression",
                "explanation": "MinMaxScaler compresses inliers into a tiny range if extreme outliers exist, whereas StandardScaler preserves distribution variance."
            },
            {
                "id": 2,
                "question": "What formula defines Z-score standardization?",
                "options": ["(x - min) / (max - min)", "(x - mean) / std", "x / max", "log(x + 1)"],
                "answer": "(x - mean) / std",
                "explanation": "Z-score standardization subtracts the mean and divides by standard deviation."
            },
            {
                "id": 3,
                "question": "To avoid data leakage during feature scaling, when should fit() be called on the scaler?",
                "options": ["On the combined train and test dataset", "Only on the training set", "Only on the test set", "After model deployment"],
                "answer": "Only on the training set",
                "explanation": "Scalers must be fit strictly on training data to avoid leaking test set statistics into the pipeline."
            }
        ]
    ),
    make_mod(
        "m03", "Module 03 — Exploratory Data Analysis (EDA)",
        "Data distributions, correlation matrices, outlier detection, and statistical profiling.", 3,
        "E5m4s-pPz8E", "Prof. Deepa Gupta", "IIT Madras", "NPTEL Stream", "29:50",
        "Exploratory Data Analysis techniques isolating correlation matrices, heatmaps, interquartile ranges (IQR), and leverage points.",
        """### Overview & Learning Objectives
Exploratory Data Analysis (EDA) allows engineers to understand data structures, identify anomalous leverage points, and uncover relationships before fitting complex estimators.

### Key Concepts
1. **Pearson Correlation Coefficient**: Measures linear relationship strength between $[-1, 1]$.
2. **Interquartile Range (IQR)**: Identifies statistical outliers beyond $[Q1 - 1.5 \\times IQR, Q3 + 1.5 \\times IQR]$.
3. **Correlation Profiling**: Detecting multicollinearity between candidate predictor variables.

### Code Example
```python
import pandas as pd
import numpy as np

df = pd.DataFrame({
    'feature_a': [10, 12, 14, 15, 100], # 100 is an outlier
    'feature_b': [20, 24, 28, 30, 35]
})

# IQR Outlier Detection
Q1 = df['feature_a'].quantile(0.25)
Q3 = df['feature_a'].quantile(0.75)
IQR = Q3 - Q1
outliers = df[(df['feature_a'] < Q1 - 1.5*IQR) | (df['feature_a'] > Q3 + 1.5*IQR)]
print("Detected Outliers:\\n", outliers)
```

### Key Takeaways
- Outliers distort mean calculations and linear model slopes; IQR or median statistics provide robust alternatives.
- High correlation ($|r| > 0.85$) between predictors indicates multicollinearity.""",
        [
            {
                "id": 1,
                "question": "What does a Pearson correlation coefficient of -0.85 indicate between two variables?",
                "options": ["Strong positive correlation", "Strong negative linear relationship", "No relationship", "Non-linear dependency"],
                "answer": "Strong negative linear relationship",
                "explanation": "A coefficient near -1 represents a strong inverse linear relationship."
            },
            {
                "id": 2,
                "question": "How is the Interquartile Range (IQR) calculated?",
                "options": ["Q3 - Q1", "Q3 + Q1", "Mean - Median", "Max - Min"],
                "answer": "Q3 - Q1",
                "explanation": "IQR is the difference between the 75th percentile (Q3) and 25th percentile (Q1)."
            },
            {
                "id": 3,
                "question": "Which statistical measure is most robust against extreme numerical outliers?",
                "options": ["Mean", "Median", "Standard Deviation", "Variance"],
                "answer": "Median",
                "explanation": "The median represents the 50th percentile value and is not skewed by extreme values."
            }
        ]
    ),
    make_mod(
        "m04", "Module 04 — Feature Engineering",
        "One-hot encoding, feature extraction, polynomial features, and dimension reduction.", 4,
        "3e2p-Z5z2Xg", "Dr. B. Ravindran", "IIT Madras", "NPTEL", "31:10",
        "Transforming raw observations into numerical feature vectors using One-Hot encoding, target encoding, and PCA dimension reduction.",
        """### Overview & Learning Objectives
Raw categorical values and text must be transformed into numerical matrix representations. Learn encoding strategies and dimensionality reduction techniques.

### Key Concepts
1. **One-Hot Encoding**: Converting categorical text values into binary indicator vectors.
2. **Polynomial Features**: Generating non-linear interaction features ($x_1^2, x_1 x_2, x_2^2$).
3. **Principal Component Analysis (PCA)**: Projecting high-dimensional features onto orthogonal axes of maximum variance.

### Code Example
```python
import pandas as pd
from sklearn.decomposition import PCA

df = pd.DataFrame({'city': ['Chennai', 'Bengaluru', 'Delhi', 'Chennai']})
# One-hot encoding
df_encoded = pd.get_dummies(df, columns=['city'])
print("One-Hot Encoded:\\n", df_encoded)
```

### Key Takeaways
- One-Hot encoding creates $N$ sparse columns; drop one dummy column to avoid the dummy variable trap in linear models.
- PCA reduces feature space while retaining maximal cumulative variance.""",
        [
            {
                "id": 1,
                "question": "Why drop one binary column when applying One-Hot Encoding for Linear Regression?",
                "options": ["To save memory", "To prevent perfect multicollinearity (dummy variable trap)", "To speed up gradient descent", "It is mandatory for tree models"],
                "answer": "To prevent perfect multicollinearity (dummy variable trap)",
                "explanation": "Retaining all one-hot columns causes perfect linear correlation among features, breaking matrix inversion."
            },
            {
                "id": 2,
                "question": "What is the primary objective of Principal Component Analysis (PCA)?",
                "options": ["Increase total features", "Project data onto orthogonal axes that maximize variance", "Convert categorical variables to integers", "Handle missing values"],
                "answer": "Project data onto orthogonal axes that maximize variance",
                "explanation": "PCA finds principal components that capture maximum variance while reducing dimensions."
            },
            {
                "id": 3,
                "question": "When generating polynomial features of degree 2 for 2 features (A, B), what new interaction term is produced?",
                "options": ["A / B", "A * B", "A + B", "log(A)"],
                "answer": "A * B",
                "explanation": "Polynomial features of degree 2 include squared terms (A², B²) and interaction term (A*B)."
            }
        ]
    ),
    make_mod(
        "m05", "Module 05 — Regression Algorithms",
        "Linear Regression, Cost functions, Gradient Descent optimization, and regularization.", 5,
        "zM4VZR0px8E", "Prof. Sukhendu Das", "IIT Madras", "NPTEL", "35:20",
        "Fitting continuous models with Ordinary Least Squares, Mean Squared Error loss functions, L1 Lasso, and L2 Ridge regularization.",
        """### Overview & Learning Objectives
Regression models fit continuous target variables by minimizing loss functions. Master Ordinary Least Squares, Gradient Descent optimization, and L1/L2 regularization.

### Key Concepts
1. **Ordinary Least Squares (OLS)**: Minimizing the sum of squared residuals $J(\\theta) = \\frac{1}{2m} \\sum (h_\\theta(x) - y)^2$.
2. **L1 Lasso Regularization**: Adds absolute weight penalty $\\lambda \\sum |\\theta_j|$, driving irrelevant feature weights to zero.
3. **L2 Ridge Regularization**: Adds squared weight penalty $\\lambda \\sum \\theta_j^2$, shrinking weights smoothly.

### Code Example
```python
import numpy as np

# Gradient Descent step for Linear Regression
def gradient_descent_step(X, y, weights, lr):
    m = len(y)
    predictions = X.dot(weights)
    errors = predictions - y
    gradient = (1/m) * X.T.dot(errors)
    weights -= lr * gradient
    return weights
```

### Key Takeaways
- Lasso (L1) performs automatic feature selection by zeroing out coefficient weights.
- Ridge (L2) prevents overfitting when features are correlated without discarding features.""",
        [
            {
                "id": 1,
                "question": "Which regularization technique can drive feature coefficients exactly to zero?",
                "options": ["L2 Ridge", "L1 Lasso", "ElasticNet with L1=0", "OLS"],
                "answer": "L1 Lasso",
                "explanation": "L1 Lasso regularization imposes a sharp diamond constraint penalty, zeroing out redundant coefficients."
            },
            {
                "id": 2,
                "question": "What cost function is minimized in standard Linear Regression?",
                "options": ["Binary Cross-Entropy", "Mean Squared Error (MSE)", "Hinge Loss", "Kullback-Leibler Divergence"],
                "answer": "Mean Squared Error (MSE)",
                "explanation": "Linear Regression minimizes the mean of squared residual errors between predictions and targets."
            },
            {
                "id": 3,
                "question": "What happens if the learning rate alpha in Gradient Descent is set too large?",
                "options": ["Model converges immediately", "Gradient Descent may overshoot the minimum and diverge", "Loss function drops to zero", "Weights become unchangeable"],
                "answer": "Gradient Descent may overshoot the minimum and diverge",
                "explanation": "An overly large learning rate causes step sizes to jump past minimum points, leading to divergence."
            }
        ]
    ),
    make_mod(
        "m06", "Module 06 — Classification Algorithms",
        "Logistic Regression, Decision Trees, Random Forests, and KNN.", 6,
        "4b5d3muPQjU", "Dr. B. Ravindran", "IIT Madras", "NPTEL", "34:00",
        "Constructing decision boundaries with Logistic Regression sigmoid outputs, Gini impurity decision trees, and ensemble Random Forests.",
        """### Overview & Learning Objectives
Classification predicts discrete class labels. Explore sigmoid activation outputs, decision tree splits using Gini impurity, and ensemble bagging with Random Forests.

### Key Concepts
1. **Sigmoid Activation**: Mapping linear real-valued scores into probabilities $\\sigma(z) = \\frac{1}{1 + e^{-z}} \\in (0, 1)$.
2. **Gini Impurity**: Measuring node purity $G = 1 - \\sum p_i^2$.
3. **Random Forest Ensemble**: Combining multiple decorrelated decision trees trained on bootstrap samples (Bagging).

### Code Example
```python
import numpy as np

def sigmoid(z):
    return 1 / (1 + np.exp(-z))

def predict_class(X, weights, threshold=0.5):
    probabilities = sigmoid(np.dot(X, weights))
    return (probabilities >= threshold).astype(int)
```

### Key Takeaways
- Logistic Regression outputs calibrated probability estimates for binary classification.
- Random Forests reduce variance and overfitting compared to single deep decision trees.""",
        [
            {
                "id": 1,
                "question": "What is the output range of the Sigmoid activation function?",
                "options": ["[-1, 1]", "[0, 1]", "[-inf, +inf]", "[0, +inf]"],
                "answer": "[0, 1]",
                "explanation": "The sigmoid function maps any real number into the probability range between 0 and 1."
            },
            {
                "id": 2,
                "question": "What metric does a Decision Tree split on to minimize node heterogeneity?",
                "options": ["Mean Squared Error", "Gini Impurity or Information Gain", "R-squared", "Silhouette Score"],
                "answer": "Gini Impurity or Information Gain",
                "explanation": "Classification decision trees evaluate splits using Gini impurity or Entropy (Information Gain)."
            },
            {
                "id": 3,
                "question": "How does Random Forest prevent individual decision trees from overfitting?",
                "options": ["By forcing all trees to share weights", "By bootstrap sampling data and selecting random feature subsets at each split", "By converting trees to linear models", "By disabling depth limits"],
                "answer": "By bootstrap sampling data and selecting random feature subsets at each split",
                "explanation": "Random Forests use bagging (bootstrap aggregating) and random feature selection to decorrelate individual trees."
            }
        ]
    ),
    make_mod(
        "m07", "Module 07 — Model Evaluation & Metrics",
        "Confusion Matrix, ROC-AUC, Precision-Recall trade-offs, and cross-validation.", 7,
        "0B5eIE_1vpU", "Dr. B. Ravindran", "IIT Madras", "NPTEL", "27:45",
        "Evaluating classifier performance using Confusion Matrices, Precision, Recall, F1-scores, and ROC-AUC curve diagnostics.",
        """### Overview & Learning Objectives
Accuracy alone is misleading on imbalanced datasets. Learn how to evaluate models using Precision, Recall, F1-Score, and ROC-AUC diagnostics.

### Key Concepts
1. **Confusion Matrix**: Categorizing predictions into True Positives (TP), False Positives (FP), True Negatives (TN), and False Negatives (FN).
2. **Precision vs. Recall**:
   - Precision = $\\frac{TP}{TP + FP}$ (Quality of positive claims)
   - Recall = $\\frac{TP}{TP + FN}$ (Coverage of actual positives)
3. **F1-Score**: Harmonic mean of Precision and Recall $F1 = 2 \\times \\frac{P \\times R}{P + R}$.

### Code Example
```python
def compute_metrics(tp, fp, fn, tn):
    precision = tp / (tp + fp) if (tp + fp) > 0 else 0
    recall = tp / (tp + fn) if (tp + fn) > 0 else 0
    f1 = 2 * (precision * recall) / (precision + recall) if (precision + recall) > 0 else 0
    return {"precision": precision, "recall": recall, "f1_score": f1}
```

### Key Takeaways
- In medical diagnosis or fraud detection, high Recall is prioritized over raw accuracy.
- ROC-AUC measures true positive rate against false positive rate across all decision thresholds.""",
        [
            {
                "id": 1,
                "question": "In a medical screening test where missing a disease is dangerous, which metric should be maximized?",
                "options": ["Precision", "Recall", "Accuracy", "Specificity"],
                "answer": "Recall",
                "explanation": "Recall measures the proportion of actual positive cases detected, minimizing false negatives."
            },
            {
                "id": 2,
                "question": "What does an ROC-AUC score of 0.5 represent?",
                "options": ["Perfect classifier performance", "Performance no better than random guessing", "Severe overfitting", "100% precision"],
                "answer": "Performance no better than random guessing",
                "explanation": "An Area Under the ROC Curve of 0.5 indicates a classifier that performs identically to random coin flipping."
            },
            {
                "id": 3,
                "question": "What is the formula for the F1-Score?",
                "options": ["(Precision + Recall) / 2", "2 * (Precision * Recall) / (Precision + Recall)", "TP / (TP + FP)", "TN / (TN + FP)"],
                "answer": "2 * (Precision * Recall) / (Precision + Recall)",
                "explanation": "F1-Score is the harmonic mean of Precision and Recall."
            }
        ]
    ),
    make_mod(
        "m08", "Module 08 — Model Selection & Hyperparameter Tuning",
        "GridSearchCV, RandomizedSearch, Bayesian Optimization, and preventing leakage.", 8,
        "HdlDYng8g9s", "Prof. Deepa Gupta", "IIT Madras", "NPTEL", "30:15",
        "Hyperparameter space exploration using K-Fold cross-validation, GridSearchCV, and preventing data leakage across folds.",
        """### Overview & Learning Objectives
Hyperparameters control model capacity and regularization strength. Learn systematic search techniques and K-Fold cross-validation.

### Key Concepts
1. **K-Fold Cross-Validation**: Splitting training data into $K$ equal folds to evaluate out-of-fold generalization error.
2. **GridSearchCV**: Exhaustive evaluation over a discrete grid of hyperparameter combinations.
3. **Data Leakage Prevention**: Ensuring preprocessing transformations are recalculated within each cross-validation loop.

### Code Example
```python
from sklearn.model_selection import GridSearchCV
from sklearn.ensemble import RandomForestClassifier

param_grid = {
    'n_estimators': [50, 100],
    'max_depth': [5, 10, None]
}
grid = GridSearchCV(RandomForestClassifier(), param_grid, cv=5, scoring='f1')
```

### Key Takeaways
- K-Fold cross-validation provides an unbiased estimate of generalization performance.
- Never transform the full dataset before splitting into folds; use Scikit-Learn Pipelines to prevent leakage.""",
        [
            {
                "id": 1,
                "question": "What is the primary benefit of K-Fold cross-validation over a single train/test split?",
                "options": ["Reduces training time", "Provides a more robust, low-variance estimate of model generalization", "Eliminates the need for hyperparameters", "Guarantees 100% accuracy"],
                "answer": "Provides a more robust, low-variance estimate of model generalization",
                "explanation": "Averaging performance across K folds reduces evaluation variance caused by arbitrary train/test splits."
            },
            {
                "id": 2,
                "question": "How does RandomizedSearchCV differ from GridSearchCV?",
                "options": ["RandomizedSearchCV checks every single parameter combination", "RandomizedSearchCV samples a fixed number of parameter settings from specified distributions", "RandomizedSearchCV does not use cross-validation", "RandomizedSearchCV only works on regression"],
                "answer": "RandomizedSearchCV samples a fixed number of parameter settings from specified distributions",
                "explanation": "RandomizedSearchCV samples combinations randomly, making it far faster when searching large parameter spaces."
            },
            {
                "id": 3,
                "question": "Why must feature scaling be performed inside cross-validation folds instead of on the whole dataset upfront?",
                "options": ["Scaling upfront causes data leakage from validation folds into training folds", "Scaling upfront slows down Python", "Scaling inside folds changes data types", "Scikit-learn requires it"],
                "answer": "Scaling upfront causes data leakage from validation folds into training folds",
                "explanation": "Calculating global mean/std over the entire dataset leaks validation distribution statistics into the training process."
            }
        ]
    ),
    make_mod(
        "m09", "Module 09 — Deployment & API Serving",
        "Exporting models (ONNX/Joblib), FastAPI microservices, and containerization.", 9,
        "tLKKmouUams", "IIT NPTEL System Team", "IIT Madras", "NPTEL", "33:00",
        "Exporting model binaries using Joblib/ONNX and serving RESTful inference endpoints with FastAPI and Docker containers.",
        """### Overview & Learning Objectives
A machine learning model creates value only when integrated into production application pipelines. Learn serialization and REST API serving.

### Key Concepts
1. **Model Serialization**: Saving trained weights to disk binaries using `joblib` or open formats like `ONNX`.
2. **RESTful Inference Service**: Wrapping model predictions inside asynchronous web frameworks like FastAPI.
3. **Containerization**: Packaging dependencies and code into reproducible OCI Docker containers.

### Code Example
```python
import joblib
from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI()
model = joblib.load("classifier_v1.pkl")

class Features(BaseModel):
    age: float
    income: float

@app.post("/predict")
def predict(data: Features):
    prediction = model.predict([[data.age, data.income]])
    return {"class": int(prediction[0])}
```

### Key Takeaways
- Use `joblib` for Scikit-Learn models and `ONNX` for cross-platform neural network deployments.
- Expose Pydantic request models in FastAPI to enforce strict input type validation.""",
        [
            {
                "id": 1,
                "question": "Which Python library is optimized for serializing Scikit-Learn models containing large NumPy arrays?",
                "options": ["pickle", "joblib", "json", "csv"],
                "answer": "joblib",
                "explanation": "Joblib is optimized for efficiently serializing large NumPy array buffers."
            },
            {
                "id": 2,
                "question": "What is the primary role of FastAPI Pydantic models in ML inference endpoints?",
                "options": ["Train model weights", "Validate and sanitize incoming HTTP request payloads", "Database indexing", "GPU acceleration"],
                "answer": "Validate and sanitize incoming HTTP request payloads",
                "explanation": "Pydantic data models validate schema inputs, casting types and returning clear errors for invalid payloads."
            },
            {
                "id": 3,
                "question": "What is the advantage of exporting models to the open ONNX format?",
                "options": ["Cross-platform compatibility and language-agnostic deployment", "It requires no CPU memory", "It eliminates the need for APIs", "It automatically labels data"],
                "answer": "Cross-platform compatibility and language-agnostic deployment",
                "explanation": "ONNX provides a standardized graph representation executable across Python, C++, C#, and edge devices."
            }
        ]
    ),
    make_mod(
        "m10", "Module 10 — End-to-End Machine Learning",
        "Full production pipeline orchestration, monitoring drift, and CI/CD integration.", 10,
        "aircAruvnKk", "Dr. B. Ravindran", "IIT Madras", "NPTEL", "36:40",
        "Full production machine learning lifecycle orchestration, tracking data drift metrics, automated retraining triggers, and CI/CD deployment.",
        """### Overview & Learning Objectives
Complete your Machine Learning journey by orchestrating end-to-end production systems, monitoring data drift, and triggering automated retraining.

### Key Concepts
1. **Production Pipeline Orchestration**: Modularizing ingestion, cleaning, training, evaluation, and deployment steps.
2. **Concept & Data Drift Monitoring**: Detecting statistical divergence between production input data and training distributions.
3. **CI/CD for Machine Learning**: Automated testing, model validation gates, and zero-downtime blue-green deployments.

### Code Example
```python
def check_data_drift(train_mean, prod_mean, threshold=0.15):
    drift_pct = abs(train_mean - prod_mean) / train_mean
    if drift_pct > threshold:
        print(f"⚠️ Data Drift Detected: {drift_pct*100:.1f}% shift. Triggering pipeline retraining.")
        return True
    return False
```

### Key Takeaways
- Production models degrade over time as real-world distributions drift; monitoring metrics is mandatory.
- Automate evaluation gates before pushing new model binaries into production routes.""",
        [
            {
                "id": 1,
                "question": "What is 'Data Drift' in production machine learning?",
                "options": ["Hardware failure in servers", "Statistical shift in incoming production feature distributions compared to training data", "Deleting test dataset", "Slow API response times"],
                "answer": "Statistical shift in incoming production feature distributions compared to training data",
                "explanation": "Data drift occurs when production input statistical distributions change over time, degrading model accuracy."
            },
            {
                "id": 2,
                "question": "What is the main purpose of an automated CI/CD pipeline in MLOps?",
                "options": ["To write code automatically", "To run tests, evaluate new models against baseline benchmarks, and deploy safely", "To delete raw data", "To replace software engineers"],
                "answer": "To run tests, evaluate new models against baseline benchmarks, and deploy safely",
                "explanation": "CI/CD automates linting, test execution, benchmark model evaluation, and safe container deployments."
            },
            {
                "id": 3,
                "question": "What action should an MLOps system take when severe concept drift is detected?",
                "options": ["Ignore the drift", "Trigger automated data re-labeling and pipeline retraining", "Increase server RAM", "Delete model logs"],
                "answer": "Trigger automated data re-labeling and pipeline retraining",
                "explanation": "Detecting concept drift requires updating training datasets with recent data and retraining model estimators."
            }
        ]
    )
]

print(f"AML modules generated: {len(aml_mods)}")
