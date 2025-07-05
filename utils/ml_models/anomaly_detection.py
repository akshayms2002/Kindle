import pandas as pd
import numpy as np
import random
from sklearn.ensemble import IsolationForest
from sklearn.preprocessing import LabelEncoder, StandardScaler
import joblib
import os

# For reproducibility
np.random.seed(42)
random.seed(42)

def generate_class_data(mean_score, std, size, obs_choices):
    """Generate a DataFrame for a single class with scores centered at mean_score"""
    data = {
        'overall_score': np.clip(np.random.normal(mean_score, std, size), 1, 5).round(2),
        'cognitive_score': np.clip(np.random.normal(mean_score, std, size), 1, 5).round(2),
        'language_score': np.clip(np.random.normal(mean_score, std, size), 1, 5).round(2),
        'motor_score': np.clip(np.random.normal(mean_score, std, size), 1, 5).round(2),
        'social_emotional_score': np.clip(np.random.normal(mean_score, std, size), 1, 5).round(2),
        'observations': [random.choice(obs_choices) for _ in range(size)]
    }
    return pd.DataFrame(data)

def train_anomaly_detection_model():
    """Train and save the anomaly detection model for early intervention alerts"""
    # Generate balanced dataset
    samples_per_class = 166  # approx 500/3

    # Generate data for each class with score means chosen to fall into the corresponding label range:
    df_good = generate_class_data(mean_score=4.5, std=0.3, size=samples_per_class, obs_choices=['good', 'neutral'])
    df_good['target_label'] = 'good'

    df_medium = generate_class_data(mean_score=3.2, std=0.3, size=samples_per_class, obs_choices=['neutral'])
    df_medium['target_label'] = 'medium'

    df_bad = generate_class_data(mean_score=1.8, std=0.3, size=samples_per_class, obs_choices=['bad', 'neutral'])
    df_bad['target_label'] = 'bad'

    # Combine into one DataFrame
    df = pd.concat([df_good, df_medium, df_bad], ignore_index=True)

    # Shuffle the dataset so classes are mixed
    df = df.sample(frac=1, random_state=42).reset_index(drop=True)

    # Preprocessing
    le_obs = LabelEncoder()
    le_label = LabelEncoder()
    df['observations'] = le_obs.fit_transform(df['observations'])
    df['target_label'] = le_label.fit_transform(df['target_label'])

    # Simulate participation_score
    df['participation_score'] = np.clip(np.random.normal(3, 1, size=len(df)), 1, 5).round(2)

    # Features to consider for anomaly detection
    features = ['overall_score', 'cognitive_score', 'language_score', 'motor_score', 'social_emotional_score', 'participation_score']

    X = df[features]

    # Scale features
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(X)

    # Train Isolation Forest
    model = IsolationForest(contamination=0.05, random_state=42)  # ~5% anomalies expected
    model.fit(X_scaled)

    # Predict anomalies (-1 means anomaly)
    df['anomaly'] = model.predict(X_scaled)

    # Flagged kids (anomalies)
    flagged_kids = df[df['anomaly'] == -1]
    print(f"Total flagged kids: {len(flagged_kids)}")
    
    # Save model and preprocessing components
    save_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ml_models', 'saved_models')
    os.makedirs(save_dir, exist_ok=True)
    
    joblib.dump(model, os.path.join(save_dir, 'anomaly_detection_model.pkl'))
    joblib.dump(scaler, os.path.join(save_dir, 'anomaly_detection_scaler.pkl'))
    
    print(f"Anomaly detection model and components saved to {save_dir}")
    
    return model, scaler

if __name__ == "__main__":
    train_anomaly_detection_model()