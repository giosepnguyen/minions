
from main import convert_gemini_response, AIAssessmentOutput

fake_candidates = [
    {
        "disease_id": 101,
        "disease_name": "Test Disease",
        "description": "Synthetic test description",
        "matched_symptoms": [
            {
                "symptom_id": 1,
                "symptom_name": "Headache",
                "symptom_name_vi": "Đau đầu",
            }
        ],
        "mapping_evidence": [
            {
                "symptom_id": 1,
                "status": "verified",
                "support_level": "test_only",
            }
        ],
    }
]

fake_ai_result = {
    "status": "COMPLETED",
    "urgency_level": "Low",
    "assessment_result": {
        "suspected_condition": ["  TEST DISEASE  "],
        "reasoning": "Synthetic reasoning for testing.",
        "disease_overview": "Synthetic overview.",
        "uncertainty_disclaimer": "This is not a real assessment.",
        "next_steps": ["Synthetic next step."],
    },
}

result = convert_gemini_response(
    session_id="test_completed_001",
    ai_result=fake_ai_result,
    candidate_diseases=fake_candidates,
)

validated = AIAssessmentOutput.model_validate(result)

print(validated.model_dump_json(indent=2))

assert validated.status == "COMPLETED"

condition = validated.nextAction.assessmentResult.possibleConditions[0]

assert condition.diseaseId == 101
assert condition.diseaseName == "Test Disease"
assert condition.supportingFactors[0].symptomId == 1

print("\nALL TESTS PASSED")
