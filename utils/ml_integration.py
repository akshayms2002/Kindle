import pandas as pd
import numpy as np
from sklearn.preprocessing import StandardScaler
from sklearn.ensemble import IsolationForest
from sklearn.cluster import KMeans
import joblib
import os
import logging

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

class MLModelIntegration:
    """Class to integrate ML models for comprehensive child assessment analysis"""
    
    def __init__(self):
        """Initialize ML models and components"""
        self.models_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'ml_models', 'saved_models')
        os.makedirs(self.models_dir, exist_ok=True)
        
        # Mapping of numeric labels to text labels for classification model
        self.classification_labels = {0: 'good', 1: 'medium', 2: 'bad'}
        
        # Mapping of skill scores to domain names
        self.skill_domains = {
            'cognitive_score': 'Cognitive',
            'language_score': 'Language',
            'motor_score': 'Motor',
            'social_emotional_score': 'Social-Emotional'
        }
        
        # Try to load models, train if not available
        try:
            self.load_models()
        except Exception as e:
            logger.error(f"Error loading models: {e}")
            logger.info("Models will be trained on first use")
    
    def load_models(self):
        """Load all ML models and their components"""
        try:
            # Classification model components
            self.classification_model = joblib.load(os.path.join(self.models_dir, 'classification_model.pkl'))
            self.classification_scaler = joblib.load(os.path.join(self.models_dir, 'classification_scaler.pkl'))
            
            # Anomaly detection model components
            self.anomaly_model = joblib.load(os.path.join(self.models_dir, 'anomaly_detection_model.pkl'))
            self.anomaly_scaler = joblib.load(os.path.join(self.models_dir, 'anomaly_detection_scaler.pkl'))
            
            # Skill gap model components
            self.skill_gap_kmeans = joblib.load(os.path.join(self.models_dir, 'skill_gap_kmeans.pkl'))
            self.skill_gap_scaler = joblib.load(os.path.join(self.models_dir, 'skill_gap_scaler.pkl'))
            self.skill_gap_pca = joblib.load(os.path.join(self.models_dir, 'skill_gap_pca.pkl'))
            
            logger.info("All ML models loaded successfully")
            return True
        except FileNotFoundError as e:
            logger.warning(f"Model file not found: {e}")
            return False
        except Exception as e:
            logger.error(f"Error loading models: {e}")
            return False
    
    def predict_performance_group(self, assessment_data):
        """
        Predict performance group (good, medium, bad) based on assessment scores
        
        Args:
            assessment_data (dict): Dictionary containing assessment scores
                
        Returns:
            str: Predicted performance group ('good', 'medium', or 'bad')
        """
        try:
            # Ensure models are loaded
            if not hasattr(self, 'classification_model') or not hasattr(self, 'classification_scaler'):
                if not self.load_models():
                    return 'unknown'
            
            # Prepare input data
            input_data = {
                'overall_score': assessment_data.get('overall_score', 0),
                'cognitive_score': assessment_data.get('cognitive_score', 0),
                'language_score': assessment_data.get('language_score', 0),
                'motor_score': assessment_data.get('motor_score', 0),
                'social_emotional_score': assessment_data.get('social_emotional_score', 0),
                'observations': assessment_data.get('observations', 0)
            }
            
            # Convert to DataFrame
            input_df = pd.DataFrame([input_data])
            
            # Scale input data
            input_scaled = self.classification_scaler.transform(input_df)
            
            # Make prediction
            prediction = self.classification_model.predict(input_scaled)[0]
            
            # Map numeric label to text label
            performance_group = self.classification_labels.get(prediction, 'unknown')
            
            logger.info(f"Performance group prediction: {performance_group}")
            return performance_group
        
        except Exception as e:
            logger.error(f"Error predicting performance group: {str(e)}")
            return 'unknown'
    
    def detect_early_intervention(self, assessment_data):
        """
        Detect if a child needs early intervention based on anomaly detection
        
        Args:
            assessment_data (dict): Dictionary containing assessment scores
                
        Returns:
            tuple: (is_at_risk (bool), risk_score (float))
        """
        try:
            # Ensure models are loaded
            if not hasattr(self, 'anomaly_model') or not hasattr(self, 'anomaly_scaler'):
                if not self.load_models():
                    return False, 0
            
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
            input_scaled = self.anomaly_scaler.transform(input_df)
            
            # Make prediction (-1 for anomaly, 1 for normal)
            prediction = self.anomaly_model.predict(input_scaled)[0]
            
            # Get anomaly score (negative score means more anomalous)
            anomaly_score = self.anomaly_model.score_samples(input_scaled)[0]
            
            # Convert to risk score (0-100, higher means more at risk)
            risk_score = max(0, min(100, int((1 - anomaly_score) * 100)))
            
            # Determine if at risk
            is_at_risk = prediction == -1
            
            logger.info(f"Early intervention detection: is_at_risk={is_at_risk}, risk_score={risk_score}")
            return is_at_risk, risk_score
        
        except Exception as e:
            logger.error(f"Error detecting early intervention need: {str(e)}")
            return False, 0
    
    def analyze_skill_gaps(self, assessment_data):
        """
        Analyze skill gaps to identify which domains a child struggles with most
        
        Args:
            assessment_data (dict): Dictionary containing assessment scores
                
        Returns:
            dict: Skill gap analysis results
                Keys: weakest_skill, weakest_score, skill_ranking, cluster
        """
        try:
            # Ensure models are loaded
            if not hasattr(self, 'skill_gap_kmeans') or not hasattr(self, 'skill_gap_scaler'):
                if not self.load_models():
                    return {
                        'weakest_skill': 'Unknown',
                        'weakest_score': 0,
                        'skill_ranking': [],
                        'cluster': -1
                    }
            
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
            input_scaled = self.skill_gap_scaler.transform(input_df)
            
            # Predict cluster
            cluster = self.skill_gap_kmeans.predict(input_scaled)[0]
            
            # Transform to PCA space (for visualization if needed)
            pca_coords = self.skill_gap_pca.transform(input_scaled)[0]
            
            # Prepare result
            result = {
                'weakest_skill': self.skill_domains.get(weakest_skill, weakest_skill),
                'weakest_score': float(weakest_score),
                'skill_ranking': [self.skill_domains.get(skill, skill) for skill in skill_ranking],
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
                'cluster': -1
            }
    
    def generate_insights(self, performance_group, is_at_risk, weakest_skill):
        """Generate human-readable insights based on ML results"""
        insights = ""
        
        # Performance group insights
        if performance_group == 'good':
            insights += "This student is performing well across most skill domains. "
            insights += "Continue to provide challenging activities to maintain engagement and growth.\n\n"
        elif performance_group == 'medium':
            insights += "This student is performing at an average level. "
            insights += "Focus on providing a mix of support and challenge to help them progress.\n\n"
        elif performance_group == 'bad':
            insights += "This student is performing below expectations in several areas. "
            insights += "Consider providing additional support and more frequent check-ins.\n\n"
        
        # Early intervention insights
        if is_at_risk:
            insights += "⚠️ EARLY INTERVENTION ALERT: This student may benefit from additional support. "
            insights += "Consider scheduling a parent meeting to discuss targeted interventions.\n\n"
        
        # Skill gap insights
        if weakest_skill != 'Unknown':
            insights += f"Focus Area: {weakest_skill}\n"
            
            if weakest_skill == 'Cognitive':
                insights += "Suggested activities: Puzzles, memory games, sorting and classifying objects, "
                insights += "problem-solving tasks, and activities that encourage critical thinking.\n"
            elif weakest_skill == 'Language':
                insights += "Suggested activities: Storytelling, vocabulary games, rhyming activities, "
                insights += "conversation practice, and activities that encourage verbal expression.\n"
            elif weakest_skill == 'Motor':
                insights += "Suggested activities: Drawing, cutting, building with blocks, outdoor play, "
                insights += "dance, and activities that develop both fine and gross motor skills.\n"
            elif weakest_skill == 'Social-Emotional':
                insights += "Suggested activities: Group games, role-playing, emotion identification activities, "
                insights += "sharing exercises, and activities that build empathy and self-regulation.\n"
        
        return insights
    
    def comprehensive_analysis(self, assessment_data_list, child_ids):
        """
        Perform comprehensive analysis on multiple assessments
        
        Args:
            assessment_data_list (list): List of dictionaries containing assessment scores
            child_ids (list): List of child IDs corresponding to each assessment
            
        Returns:
            pandas.DataFrame: Analysis results for each child
        """
        results = []
        
        for i, assessment_data in enumerate(assessment_data_list):
            try:
                child_id = child_ids[i]
                
                # Run all analyses
                performance_group = self.predict_performance_group(assessment_data)
                is_at_risk, risk_score = self.detect_early_intervention(assessment_data)
                skill_gap_results = self.analyze_skill_gaps(assessment_data)
                
                # Generate insights
                insights = self.generate_insights(
                    performance_group, 
                    is_at_risk, 
                    skill_gap_results['weakest_skill']
                )
                
                # Combine results
                result = {
                    'child_id': child_id,
                    'classification': performance_group,
                    'needs_intervention': is_at_risk,
                    'risk_score': risk_score,
                    'weakest_skill': skill_gap_results['weakest_skill'],
                    'skill_ranking': skill_gap_results['skill_ranking'],
                    'cluster': skill_gap_results['cluster'],
                    'insights': insights
                }
                
                results.append(result)
                
            except Exception as e:
                logger.error(f"Error in comprehensive analysis for child {child_ids[i]}: {str(e)}")
                # Add a placeholder result with error information
                results.append({
                    'child_id': child_ids[i],
                    'classification': 'unknown',
                    'needs_intervention': False,
                    'risk_score': 0,
                    'weakest_skill': 'Unknown',
                    'skill_ranking': [],
                    'cluster': -1,
                    'insights': f"Error analyzing assessment data: {str(e)}"
                })
        
        # Convert to DataFrame
        return pd.DataFrame(results)