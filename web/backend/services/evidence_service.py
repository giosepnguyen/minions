
from sqlalchemy.orm import Session
import models


def get_evidence_by_symptom(
    db: Session,
    symptom_id: int
):
    results = (
        db.query(
            models.Evidence,
            models.SymptomEvidence
        )
        .join(
            models.SymptomEvidence,
            models.Evidence.id == models.SymptomEvidence.evidence_id
        )
        .filter(
            models.SymptomEvidence.symptom_id == symptom_id
        )
        .order_by(models.Evidence.evidence_code)
        .all()
    )

    return [
        {
            "evidence_id": evidence.id,
            "evidence_code": evidence.evidence_code,
            "title": evidence.title,
            "organization": evidence.organization,
            "url": evidence.url,
            "publication_year": evidence.publication_year,
            "evidence_type": evidence.evidence_type,
            "verification_status": evidence.verification_status
        }
        for evidence, _ in results
    ]


def get_evidence_by_disease_symptom(
    db: Session,
    disease_symptom_id: int
):
    results = (
        db.query(
            models.Evidence,
            models.DiseaseSymptomEvidence
        )
        .join(
            models.DiseaseSymptomEvidence,
            models.Evidence.id == models.DiseaseSymptomEvidence.evidence_id
        )
        .filter(
            models.DiseaseSymptomEvidence.disease_symptom_id
            == disease_symptom_id
        )
        .order_by(models.Evidence.evidence_code)
        .all()
    )

    return [
        {
            "evidence_id": evidence.id,
            "evidence_code": evidence.evidence_code,
            "title": evidence.title,
            "organization": evidence.organization,
            "url": evidence.url,
            "publication_year": evidence.publication_year,
            "evidence_type": evidence.evidence_type,
            "verification_status": evidence.verification_status
        }
        for evidence, _ in results
    ]
