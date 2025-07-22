from sklearn.ensemble import IsolationForest
import numpy as np
import pandas as pd
from models import Assessment

def detect_anomalies(children):
    """
    Detect anomalies (children at risk) using Isolation Forest based on developmental scores.
    Returns detailed insights for flagged children.
    """
    data = []

    for child in children:
        assessments = Assessment.query.filter_by(child_id=child.id).all()
        if not assessments:
            continue

        # Extract scores
        cog = [a.cognitive_score for a in assessments if a.cognitive_score is not None]
        lang = [a.language_score for a in assessments if a.language_score is not None]
        motor = [a.motor_score for a in assessments if a.motor_score is not None]
        social = [a.social_emotional_score for a in assessments if a.social_emotional_score is not None]

        if not (cog or lang or motor or social):
            continue

        def avg(lst): return sum(lst) / len(lst) if lst else None

        row = {
            'child_id': child.id,
            'cognitive': avg(cog),
            'language': avg(lang),
            'motor': avg(motor),
            'social': avg(social)
        }

        data.append(row)

    df = pd.DataFrame(data).dropna()

    if df.empty:
        return {}

    model = IsolationForest(contamination=0.15, random_state=42)
    X = df[['cognitive', 'language', 'motor', 'social']]
    preds = model.fit_predict(X)

    flagged = {}
    for i, p in enumerate(preds):
        if p == -1:
            c_id = df.iloc[i]['child_id']
            row = df.iloc[i]
            insights = []

            # Domain-specific checks
            if row['cognitive'] < 2.0:
                insights.append({
                    'domain': 'Cognitive',
                    'score': round(row['cognitive'], 2),
                    'threshold': '< 2.0',
                    'reason': 'Low cognitive skill average',
                    'suggestion': 'Include memory games, puzzles, and matching activities'
                })
            if row['language'] < 2.0:
                insights.append({
                    'domain': 'Language',
                    'score': round(row['language'], 2),
                    'threshold': '< 2.0',
                    'reason': 'Below-average language understanding or expression',
                    'suggestion': 'Encourage storytelling, songs, and name-based games'
                })
            if row['motor'] > 4.8:
                insights.append({
                    'domain': 'Motor',
                    'score': round(row['motor'], 2),
                    'threshold': '> 4.8',
                    'reason': 'Unusually high motor activity; may indicate hyperactivity',
                    'suggestion': 'Balance with calm, fine motor activities like sorting, stacking, drawing'
                })
            if row['social'] < 2.0:
                insights.append({
                    'domain': 'Social-Emotional',
                    'score': round(row['social'], 2),
                    'threshold': '< 2.0',
                    'reason': 'Poor peer interaction or emotional expression',
                    'suggestion': 'Involve child in group tasks, circle time, and sharing exercises'
                })

            # Add fallback if no specific threshold triggered
            if not insights:
                insights.append({
                    'domain': 'Multiple',
                    'reason': 'Outlier based on score patterns',
                    'score': {
                        'Cognitive': round(row['cognitive'], 2),
                        'Language': round(row['language'], 2),
                        'Motor': round(row['motor'], 2),
                        'Social-Emotional': round(row['social'], 2)
                    },
                    'threshold': 'No single domain crossed critical threshold',
                    'suggestion': 'Monitor overall development. Review timeline and consider more frequent assessments.'
                })

            flagged[c_id] = {
                'summary': 'Child flagged due to unusual patterns in assessment scores.',
                'overall_scores': {
                    'cognitive': round(row['cognitive'], 2),
                    'language': round(row['language'], 2),
                    'motor': round(row['motor'], 2),
                    'social': round(row['social'], 2)
                },
                'insights': insights
            }

    return flagged
