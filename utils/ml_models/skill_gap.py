import pandas as pd
import numpy as np
import random
from sklearn.preprocessing import StandardScaler
from sklearn.cluster import KMeans
from sklearn.decomposition import PCA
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

def train_skill_gap_model():
    """Train and save the skill gap analysis model"""
    # Create balanced dataset (~500 rows)
    samples_per_class = 166

    df_good = generate_class_data(4.5, 0.3, samples_per_class, ['good', 'neutral'])
    df_good['target_label'] = 'good'

    df_medium = generate_class_data(3.0, 0.3, samples_per_class, ['neutral'])
    df_medium['target_label'] = 'medium'

    df_bad = generate_class_data(1.8, 0.3, samples_per_class, ['bad', 'neutral'])
    df_bad['target_label'] = 'bad'

    # Combine all classes
    df = pd.concat([df_good, df_medium, df_bad], ignore_index=True)

    # Shuffle dataset
    df = df.sample(frac=1, random_state=42).reset_index(drop=True)

    # Skill columns to use
    skill_columns = ['cognitive_score', 'language_score', 'motor_score', 'social_emotional_score']

    # Scale skill columns
    scaler = StandardScaler()
    X_scaled = scaler.fit_transform(df[skill_columns])

    # KMeans clustering
    kmeans = KMeans(n_clusters=3, random_state=42)
    clusters = kmeans.fit_predict(X_scaled)
    df['cluster'] = clusters

    # PCA for visualization or further analysis
    pca = PCA(n_components=2)
    X_pca = pca.fit_transform(X_scaled)
    df['pca1'] = X_pca[:, 0]
    df['pca2'] = X_pca[:, 1]

    # Calculate average skill score per child
    df['avg_skill_score'] = df[skill_columns].mean(axis=1)

    # Find weakest skill per child
    def find_weakest_skill(row):
        scores = row[skill_columns]
        weakest_skill = scores.idxmin()
        weakest_score = scores.min()
        return weakest_skill, weakest_score

    # Apply function to get weakest skill and score
    df['weakest_skill'], df['weakest_score'] = zip(*df.apply(find_weakest_skill, axis=1))

    # Print skill gap analysis for first 5 children
    for i in range(5):
        print(f"Child {i} struggles most with {df.loc[i, 'weakest_skill'].replace('_score', '').title()} (score: {df.loc[i, 'weakest_score']:.1f})")

    # Save model and preprocessing components
    save_dir = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), 'ml_models', 'saved_models')
    os.makedirs(save_dir, exist_ok=True)
    
    joblib.dump(kmeans, os.path.join(save_dir, 'skill_gap_kmeans.pkl'))
    joblib.dump(scaler, os.path.join(save_dir, 'skill_gap_scaler.pkl'))
    joblib.dump(pca, os.path.join(save_dir, 'skill_gap_pca.pkl'))
    
    print(f"Skill gap model and components saved to {save_dir}")
    
    return kmeans, scaler, pca

if __name__ == "__main__":
    train_skill_gap_model()