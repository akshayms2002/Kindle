import os
import joblib
import numpy as np
import pandas as pd
from flask import current_app
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Define paths to saved models
MODELS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ml_models', 'saved_models')

# Mapping of numeric labels to text labels for classification model
CLASSIFICATION_LABELS = {0: 'bad', 1: 'medium', 2: 'good'}

# Mapping of skill scores to domain names
SKILL_DOMAINS = {
    'cognitive_score': 'Cognitive',
    'language_score': 'Language',
    'motor_score': 'Motor',
    'social_emotional_score': 'Social-Emotional'
}

def load_models():
    """Load all ML models and their components"""
    try:
        # Classification model components
        classification_model = joblib.load(os.path.join(MODELS_DIR, 'classification_model.pkl'))
        classification_scaler = joblib.load(os.path.join(MODELS_DIR, 'classification_scaler.pkl'))
        
        # Anomaly detection model components
        anomaly_model = joblib.load(os.path.join(MODELS_DIR, 'anomaly_detection_model.pkl'))
        anomaly_scaler = joblib.load(os.path.join(MODELS_DIR, 'anomaly_detection_scaler.pkl'))
        
        # Skill gap model components
        skill_gap_kmeans = joblib.load(os.path.join(MODELS_DIR, 'skill_gap_kmeans.pkl'))
        skill_gap_scaler = joblib.load(os.path.join(MODELS_DIR, 'skill_gap_scaler.pkl'))
        skill_gap_pca = joblib.load(os.path.join(MODELS_DIR, 'skill_gap_pca.pkl'))
        
        logger.info("All ML models loaded successfully")
        
        return {
            'classification': {
                'model': classification_model,
                'scaler': classification_scaler
            },
            'anomaly_detection': {
                'model': anomaly_model,
                'scaler': anomaly_scaler
            },
            'skill_gap': {
                'model': skill_gap_kmeans,
                'scaler': skill_gap_scaler,
                'pca': skill_gap_pca
            }
        }
    except Exception as e:
        logger.error(f"Error loading ML models: {str(e)}")
        # If models don't exist, train them
        logger.info("Models not found. Training new models...")
        train_and_save_models()
        # Try loading again
        return load_models()

def train_and_save_models():
    """Train and save all ML models if they don't exist"""
    try:
        from utils.ml_models.classification import train_classification_model
        from utils.ml_models.anomaly_detection import train_anomaly_detection_model
        from utils.ml_models.skill_gap import train_skill_gap_model
        
        logger.info("Training classification model...")
        train_classification_model()
        
        logger.info("Training anomaly detection model...")
        train_anomaly_detection_model()
        
        logger.info("Training skill gap model...")
        train_skill_gap_model()
        
        logger.info("All models trained and saved successfully")
    except Exception as e:
        logger.error(f"Error training models: {str(e)}")
        raise

def predict_performance_group(assessment_data):
    """
    Predict performance group (good, medium, bad) based on assessment scores
    
    Args:
        assessment_data (dict): Dictionary containing assessment scores
            Required keys: overall_score, cognitive_score, language_score, 
                          motor_score, social_emotional_score
            
    Returns:
        str: Predicted performance group ('good', 'medium', or 'bad')
    """
    try:
        # Load models
        models = load_models()
        classification_model = models['classification']['model']
        classification_scaler = models['classification']['scaler']
        
        # Prepare input data
        input_data = {
            'overall_score': assessment_data.get('overall_score', 0),
            'cognitive_score': assessment_data.get('cognitive_score', 0),
            'language_score': assessment_data.get('language_score', 0),
            'motor_score': assessment_data.get('motor_score', 0),
            'social_emotional_score': assessment_data.get('social_emotional_score', 0),
            'observations': 1  # Default value, not used in prediction
        }
        
        # Convert to DataFrame
        input_df = pd.DataFrame([input_data])
        
        # Scale input data
        input_scaled = classification_scaler.transform(input_df)
        
        # Make prediction
        prediction = classification_model.predict(input_scaled)[0]
        
        # Map numeric label to text label
        performance_group = CLASSIFICATION_LABELS.get(prediction, 'unknown')
        
        logger.info(f"Performance group prediction: {performance_group}")
        return performance_group
    
    except Exception as e:
        logger.error(f"Error predicting performance group: {str(e)}")
        return 'unknown'

def detect_early_intervention(assessment_data):
    """
    Detect if a child needs early intervention based on anomaly detection
    
    Args:
        assessment_data (dict): Dictionary containing assessment scores
            Required keys: overall_score, cognitive_score, language_score, 
                          motor_score, social_emotional_score
            Optional key: participation_score
            
    Returns:
        tuple: (is_at_risk (bool), risk_score (float))
    """
    try:
        # Load models
        models = load_models()
        anomaly_model = models['anomaly_detection']['model']
        anomaly_scaler = models['anomaly_detection']['scaler']
        
        # Prepare input data
        input_data = {
            'overall_score': assessment_data.get('overall_score', 0),
            'cognitive_score': assessment_data.get('cognitive_score', 0),
            'language_score': assessment_data.get('language_score', 0),
            'motor_score': assessment_data.get('motor_score', 0),
            'social_emotional_score': assessment_data.get('social_emotional_score', 0),
            'participation_score': assessment_data.get('participation_score', 3.0)  # Default if not provided
        }
        
        # Convert to DataFrame
        input_df = pd.DataFrame([input_data])
        
        # Scale input data
        input_scaled = anomaly_scaler.transform(input_df)
        
        # Make prediction (-1 for anomaly, 1 for normal)
        prediction = anomaly_model.predict(input_scaled)[0]
        
        # Get anomaly score (negative score means more anomalous)
        anomaly_score = anomaly_model.score_samples(input_scaled)[0]
        
        # Convert to risk score (0-100, higher means more at risk)
        risk_score = max(0, min(100, int((1 - anomaly_score) * 100)))
        
        # Determine if at risk
        is_at_risk = prediction == -1
        
        logger.info(f"Early intervention detection: is_at_risk={is_at_risk}, risk_score={risk_score}")
        return is_at_risk, risk_score
    
    except Exception as e:
        logger.error(f"Error detecting early intervention need: {str(e)}")
        return False, 0

def analyze_skill_gaps(assessment_data):
    """
    Analyze skill gaps to identify which domains a child struggles with most
    
    Args:
        assessment_data (dict): Dictionary containing assessment scores
            Required keys: cognitive_score, language_score, motor_score, social_emotional_score
            
    Returns:
        dict: Skill gap analysis results
            Keys: weakest_skill, weakest_score, skill_ranking, cluster
    """
    try:
        # Load models
        models = load_models()
        skill_gap_model = models['skill_gap']['model']
        skill_gap_scaler = models['skill_gap']['scaler']
        skill_gap_pca = models['skill_gap']['pca']
        
        # Skill columns to use
        skill_columns = ['cognitive_score', 'language_score', 'motor_score', 'social_emotional_score']
        
        # Prepare input data
        input_data = {
            'cognitive_score': assessment_data.get('cognitive_score', 0),
            'language_score': assessment_data.get('language_score', 0),
            'motor_score': assessment_data.get('motor_score', 0),
            'social_emotional_score': assessment_data.get('social_emotional_score', 0)
        }
        
        # Convert to DataFrame
        input_df = pd.DataFrame([input_data])
        
        # Find weakest skill
        scores = input_df.iloc[0]
        weakest_skill = scores.idxmin()
        weakest_score = scores.min()
        
        # Rank skills from weakest to strongest
        skill_ranking = scores.sort_values().index.tolist()
        
        # Scale input data
        input_scaled = skill_gap_scaler.transform(input_df)
        
        # Predict cluster
        cluster = skill_gap_model.predict(input_scaled)[0]
        
        # Transform to PCA space (for visualization if needed)
        pca_coords = skill_gap_pca.transform(input_scaled)[0]
        
        # Prepare result
        result = {
            'weakest_skill': SKILL_DOMAINS.get(weakest_skill, weakest_skill),
            'weakest_score': float(weakest_score),
            'skill_ranking': [SKILL_DOMAINS.get(skill, skill) for skill in skill_ranking],
            'cluster': int(cluster),
            'pca_coords': pca_coords.tolist()
        }
        
        logger.info(f"Skill gap analysis: weakest_skill={result['weakest_skill']}, cluster={result['cluster']}")
        return result
    
    except Exception as e:
        logger.error(f"Error analyzing skill gaps: {str(e)}")
        return {
            'weakest_skill': 'Unknown',
            'weakest_score': 0,
            'skill_ranking': [],
            'cluster': -1,
            'pca_coords': [0, 0]
        }

def process_assessment_with_ml(assessment_data):
    """
    Process assessment data with all ML models and return comprehensive results
    
    Args:
        assessment_data (dict): Dictionary containing assessment scores
            
    Returns:
        dict: Comprehensive ML analysis results
    """
    try:
        # Run all analyses
        performance_group = predict_performance_group(assessment_data)
        is_at_risk, risk_score = detect_early_intervention(assessment_data)
        skill_gap_results = analyze_skill_gaps(assessment_data)
        
        # Combine results
        results = {
            'performance_group': performance_group,
            'early_intervention': {
                'is_at_risk': is_at_risk,
                'risk_score': risk_score
            },
            'skill_gap': skill_gap_results
        }
        
        logger.info(f"ML processing complete for assessment")
        return results
    
    except Exception as e:
        logger.error(f"Error processing assessment with ML: {str(e)}")
        return {
            'performance_group': 'unknown',
            'early_intervention': {
                'is_at_risk': False,
                'risk_score': 0
            },
            'skill_gap': {
                'weakest_skill': 'Unknown',
                'weakest_score': 0,
                'skill_ranking': [],
                'cluster': -1
            }
        }