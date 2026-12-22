
from sqlalchemy import (
    Column,
    Integer,
    String,
    Text,
    ForeignKey,
    DateTime,
    JSON,
    UniqueConstraint,
    text,
)

from database import Base


# ==========================================
# 1. CATEGORY
# ==========================================
class Category(Base):
    __tablename__ = "category"

    id = Column(
        Integer,
        primary_key=True,
        autoincrement=True
    )

    name = Column(
        String(255),
        nullable=False
    )


# ==========================================
# 2. DISEASES
# ==========================================
class Diseases(Base):
    __tablename__ = "diseases"

    id = Column(
        Integer,
        primary_key=True,
        autoincrement=True
    )

    category_id = Column(
        Integer,
        ForeignKey("category.id"),
        nullable=False
    )

    name = Column(
        String(255),
        nullable=False
    )

    description = Column(
        Text,
        nullable=True
    )

    causes = Column(
        Text,
        nullable=True
    )


# ==========================================
# 3. SYMPTOMS
# ==========================================
class Symptoms(Base):
    __tablename__ = "symptoms"
    id = Column(
        Integer,
        primary_key=True,
        autoincrement=True
    )
    name = Column(
        String(255),
        nullable=False
    )
    name_vi = Column(
        String(255),
        nullable=True
    )
    symptom_data = Column(
        JSON,
        nullable=True
)


# ==========================================
# 4. DISEASE SYMPTOMS
# ==========================================
class DiseaseSymptoms(Base):
    __tablename__ = "disease_symptoms"

    id = Column(
        Integer,
        primary_key=True,
        autoincrement=True
    )

    disease_id = Column(
        Integer,
        ForeignKey("diseases.id"),
        nullable=False
    )

    symptom_id = Column(
        Integer,
        ForeignKey("symptoms.id"),
        nullable=False
    )

    mapping_data = Column(
        JSON,
        nullable=True
    )

    __table_args__ = (
        UniqueConstraint(
            "disease_id",
            "symptom_id",
            name="unique_disease_symptom"
        ),
    )


class Evidence(Base):
    __tablename__ = "evidence"

    id = Column(
        Integer,
        primary_key=True,
        autoincrement=True
    )

    evidence_code = Column(
        String(50),
        nullable=False,
        unique=True
    )

    title = Column(
        String(500),
        nullable=True
    )

    organization = Column(
        String(255),
        nullable=True
    )

    url = Column(
        String(1000),
        nullable=True
    )

    publication_year = Column(
        Integer,
        nullable=True
    )

    evidence_type = Column(
        String(100),
        nullable=True
    )

    verification_status = Column(
        String(30),
        nullable=False,
        default="pending"
    )

    notes = Column(
        Text,
        nullable=True
    )

class SymptomEvidence(Base):

    __tablename__ = "symptom_evidence"

    id = Column(
        Integer,
        primary_key=True,
        autoincrement=True
    )

    symptom_id = Column(
        Integer,
        ForeignKey("symptoms.id"),
        nullable=False
    )

    evidence_id = Column(
        Integer,
        ForeignKey("evidence.id"),
        nullable=False
    )

    __table_args__ = (
        UniqueConstraint(
            "symptom_id",
            "evidence_id",
            name="unique_symptom_evidence"
        ),
    )


class DiseaseSymptomEvidence(Base):
    __tablename__ = "disease_symptom_evidence"

    id = Column(
        Integer,
        primary_key=True,
        autoincrement=True
    )

    disease_symptom_id = Column(
        Integer,
        ForeignKey("disease_symptoms.id"),
        nullable=False
    )

    evidence_id = Column(
        Integer,
        ForeignKey("evidence.id"),
        nullable=False
    )

    __table_args__ = (
        UniqueConstraint(
            "disease_symptom_id",
            "evidence_id",
            name="unique_disease_symptom_evidence"
        ),
    )

# ==========================================
# 5. PREVENTION
# ==========================================
class Prevention(Base):
    __tablename__ = "prevention"

    id = Column(
        Integer,
        primary_key=True,
        autoincrement=True
    )

    disease_id = Column(
        Integer,
        ForeignKey("diseases.id"),
        nullable=False
    )

    recommendation = Column(
        Text,
        nullable=False
    )


# ==========================================
# 6. REFERENCES
# ==========================================
class References(Base):
    __tablename__ = "references"

    id = Column(
        Integer,
        primary_key=True,
        autoincrement=True
    )

    disease_id = Column(
        Integer,
        ForeignKey("diseases.id"),
        nullable=False
    )

    organization = Column(
        String(255),
        nullable=True
    )

    url = Column(
        String(1000),
        nullable=True
    )


# ==========================================
# 7. EMERGENCY WARNING
# ==========================================
class EmergencyWarning(Base):
    __tablename__ = "emergency_warning"

    id = Column(
        Integer,
        primary_key=True,
        autoincrement=True
    )

    symptom_id = Column(
        Integer,
        ForeignKey("symptoms.id"),
        nullable=True
    )

    warning = Column(
        Text,
        nullable=False
    )

    severity = Column(
        String(50),
        nullable=True
    )


# ==========================================
# 8. USAGE STATISTICS
# ==========================================
class UsageStatistics(Base):
    __tablename__ = "usage_statistics"

    id = Column(
        Integer,
        primary_key=True,
        autoincrement=True
    )

    feature = Column(
        String(255),
        nullable=False
    )

    created_at = Column(
        DateTime,
        nullable=True,
        server_default=text("CURRENT_TIMESTAMP")
    )


# ==========================================
# 9. CHAT HISTORY
# ==========================================
class ChatHistory(Base):
    __tablename__ = "chat_history"

    id = Column(
        Integer,
        primary_key=True,
        autoincrement=True
    )

    session_id = Column(
        String(255),
        nullable=False
    )

    question = Column(
        Text,
        nullable=True
    )

    answer = Column(
        Text,
        nullable=True
    )

    created_at = Column(
        DateTime,
        nullable=True,
        server_default=text("CURRENT_TIMESTAMP")
    )


# ==========================================
# 10. USERS
# ==========================================
class User(Base):
    __tablename__ = "users"

    id = Column(
        Integer,
        primary_key=True,
        autoincrement=True
    )

    email = Column(
        String(255),
        nullable=False,
        unique=True
    )

    password_hash = Column(
        String(255),
        nullable=False
    )

    display_name = Column(
        String(255),
        nullable=True
    )

    terms_accepted_at = Column(
        DateTime,
        nullable=True
    )

    created_at = Column(
        DateTime,
        nullable=True,
        server_default=text("CURRENT_TIMESTAMP")
    )

    last_login_at = Column(
        DateTime,
        nullable=True
    )
