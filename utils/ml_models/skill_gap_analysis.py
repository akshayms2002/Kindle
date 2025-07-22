from models import Assessment
from collections import defaultdict

def analyze_skill_gaps(children):
    """
    Analyze skill gaps for each child by averaging domain scores across completed assessments.
    Returns a list of dictionaries containing child name, domain-wise scores, weakest domain, and support suggestion.
    """

    results = []

    for child in children:
        assessments = Assessment.query.filter_by(child_id=child.id, status='completed').all()

        if not assessments:
            continue

        # Collect domain scores
        domain_scores = defaultdict(list)
        for a in assessments:
            if a.cognitive_score is not None:
                domain_scores["Cognitive"].append(a.cognitive_score)
            if a.language_score is not None:
                domain_scores["Language"].append(a.language_score)
            if a.motor_score is not None:
                domain_scores["Motor"].append(a.motor_score)
            if a.social_emotional_score is not None:
                domain_scores["Social-Emotional"].append(a.social_emotional_score)

        # Calculate averages
        avg_scores = {
            domain: round(sum(scores) / len(scores), 2)
            for domain, scores in domain_scores.items() if scores
        }

        if not avg_scores:
            continue

        # Identify weakest domain
        weakest = min(avg_scores, key=avg_scores.get)
        weakest_score = avg_scores[weakest]

        # Support suggestions
        suggestions = {
            "Cognitive": "Use memory games, pattern puzzles, and logical activities.",
            "Language": "Introduce rhymes, storytelling, object-naming games.",
            "Motor": "Encourage fine motor skills with stacking, drawing, and bead threading.",
            "Social-Emotional": "Use circle time, cooperative play, and empathy games."
        }

        results.append({
            "child_id": child.id,
            "name": f"{child.first_name} {child.last_name}",
            "scores": avg_scores,
            "weakest_domain": weakest,
            "weakest_score": weakest_score,
            "suggestion": suggestions.get(weakest, "Provide additional support in this domain.")
        })

    return results
