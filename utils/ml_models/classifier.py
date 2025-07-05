# utils/ml_models/classifier.py

import sys
import os
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '../../')))

from flask import Flask
from models import db, Child, Assessment
from textblob import TextBlob
import joblib
import numpy as np

def run_classification():
    """Run the classification model and update child categories based on scores and remarks"""
    
    print("🧠 Starting ML classification...")

    # --- Setup Flask App Context ---
    app = Flask(__name__)
    app.config['SQLALCHEMY_DATABASE_URI'] = 'mysql+pymysql://root:@localhost/anganwadi'
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    db.init_app(app)

    # --- Helper: Get sentiment polarity ---
    def get_sentiment_class(polarity):
        if polarity > 0.2:
            return 'positive'
        elif polarity < -0.2:
            return 'negative'
        else:
            return 'neutral'

    def extract_sentiment_class(text_list):
        if not text_list:
            return 'neutral'
        polarities = [TextBlob(text).sentiment.polarity for text in text_list if isinstance(text, str) and text.strip()]
        if not polarities:
            return 'neutral'
        avg = np.mean(polarities)
        return get_sentiment_class(avg)

    # --- Load ML Model Artifacts ---
    model_dir = 'utils/ml_models/saved_models'
    try:
        le_obs = joblib.load(os.path.join(model_dir, 'observation_encoder.pkl'))
        le_label = joblib.load(os.path.join(model_dir, 'label_encoder.pkl'))
        scaler = joblib.load(os.path.join(model_dir, 'scaler.pkl'))
        model = joblib.load(os.path.join(model_dir, 'best_gradient_boosting_model.pkl'))
    except Exception as e:
        return {"success": False, "message": f"Model loading error: {e}"}

    with app.app_context():
        try:
            assessments = Assessment.query.filter(Assessment.overall_score.isnot(None)).all()
            if not assessments:
                return {"success": False, "message": "No assessments with scores found."}

            child_scores = {}
            child_remarks = {}

            for a in assessments:
                cid = a.child_id

                # Initialize storage
                if cid not in child_scores:
                    child_scores[cid] = []
                    child_remarks[cid] = []

                # Add available scores
                scores = [
                    a.overall_score,
                    a.cognitive_score,
                    a.language_score,
                    a.motor_score,
                    a.social_emotional_score,
                    getattr(a, 'creative_score', None)
                ]
                child_scores[cid].extend([s for s in scores if s is not None])

                # Add remarks
                if isinstance(a.observations, str):
                    child_remarks[cid].append(a.observations)

            final_data = []
            final_child_ids = []

            for cid in child_scores:
                if not child_scores[cid]:
                    print(f"⚠️ No scores for child {cid}, skipping.")
                    continue

                avg_score = round(np.mean(child_scores[cid]), 2)
                sentiment_class = extract_sentiment_class(child_remarks.get(cid, []))

                try:
                    obs_encoded = le_obs.transform([sentiment_class])[0]
                except Exception:
                    print(f"⚠️ Unseen sentiment label '{sentiment_class}', defaulting to 'neutral'")
                    obs_encoded = le_obs.transform(['neutral'])[0]

                features = [avg_score] * 5 + [obs_encoded]
                final_data.append(features)
                final_child_ids.append(cid)

            if not final_data:
                return {"success": False, "message": "No data to predict."}

            # Scale and predict
            X_scaled = scaler.transform(final_data)
            predictions = model.predict(X_scaled)
            decoded_preds = le_label.inverse_transform(predictions)

            # Update DB
            updated_count = 0
            for cid, pred in zip(final_child_ids, decoded_preds):
                child = db.session.get(Child, cid)
                if child:
                    try:
                        child.category = le_label.transform([pred])[0]
                        db.session.add(child)
                        updated_count += 1
                    except Exception as e:
                        print(f"❌ Error updating child ID {cid}: {e}")

            db.session.commit()
            print(f"✅ Classification completed. {updated_count} children updated.")
            return {"success": True, "message": f"Updated category for {updated_count} children."}

        except Exception as e:
            db.session.rollback()
            return {"success": False, "message": f"Error running classification: {e}"}

# --- Script Entry Point ---
if __name__ == "__main__":
    result = run_classification()
    print("✅ Classification result:", result)
