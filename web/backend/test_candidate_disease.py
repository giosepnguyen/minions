from database import SessionLocal
import models
from services.candidate_disease_service import build_candidate_diseases

db = SessionLocal()

try:
    symptoms = (
        db.query(models.Symptoms)
        .join(
            models.DiseaseSymptoms,
            models.Symptoms.id == models.DiseaseSymptoms.symptom_id
        )
        .limit(3)
        .all()
    )

    print("Selected symptoms:")
    for symptom in symptoms:
        print(symptom.id, symptom.name)

    candidates = build_candidate_diseases(db, symptoms)

    print("\nCandidate count:", len(candidates))

    for item in candidates[:3]:
        print("\nDisease:", item["disease_name"])
        print("Match count:", item["match_count"])
        print("Mapping statuses:", item["mapping_statuses"])
        print("All verified:", item["all_mappings_verified"])
        print("Evidence:", item["mapping_evidence"][:1])

except Exception as e:
    print("ERROR:", type(e).__name__, str(e))

finally:
    db.close()