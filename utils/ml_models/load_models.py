# utils/ml_models/load_models.py
import joblib
import os

BASE_PATH = os.path.join("utils", "ml_models")

def load_classifier_model():
    classifier = joblib.load(os.path.join(BASE_PATH, "best_classifier.joblib"))
    scaler = joblib.load(os.path.join(BASE_PATH, "scaler.joblib"))
    label_encoder = joblib.load(os.path.join(BASE_PATH, "label_encoder.joblib"))
    sentiment_encoder = joblib.load(os.path.join(BASE_PATH, "sentiment_encoder.joblib"))
    return classifier, scaler, label_encoder, sentiment_encoder

def load_anomaly_model():
    return joblib.load(os.path.join(BASE_PATH, "anomaly_model.joblib"))
