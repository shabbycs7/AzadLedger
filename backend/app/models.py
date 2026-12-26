"""SQLAlchemy models. Sensitive text columns use EncryptedText (encrypted before it reaches PostgreSQL)."""
from __future__ import annotations

import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    BigInteger,
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Identity,
    Index,
    Integer,
    Numeric,
    String,
    Table,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB, UUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from . import enums as e
from .crypto import EncryptedJSON, EncryptedText
from .db import Base


def enum_col(cls, **kw):
    return mapped_column(
        Enum(cls, native_enum=False, create_constraint=False, length=48, name=cls.__name__.lower(),
             values_callable=lambda c: [m.value for m in c]), **kw)


def fk(target: str, *, ondelete: str = "RESTRICT", nullable: bool = False, index: bool = True):
    return mapped_column(UUID(as_uuid=True), ForeignKey(target, ondelete=ondelete), nullable=nullable, index=index)


class PK:
    id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), primary_key=True, default=uuid.uuid4)


class Stamps:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(),
                                                 onupdate=func.now(), nullable=False)


class SoftDelete:
    deleted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


Money = Numeric(14, 2)
TS = DateTime(timezone=True)

# --------------------------------------------------------------------------- people and access

role_permissions = Table(
    "role_permissions", Base.metadata,
    Column("role_id", UUID(as_uuid=True), ForeignKey("roles.id", ondelete="CASCADE"), primary_key=True),
    Column("permission_id", UUID(as_uuid=True), ForeignKey("permissions.id", ondelete="CASCADE"), primary_key=True),
)


class Organisation(PK, Stamps, Base):
    __tablename__ = "organisations"
    name: Mapped[str] = mapped_column(String(200), unique=True)
    kind: Mapped[str] = mapped_column(String(40))
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))


class Permission(PK, Base):
    __tablename__ = "permissions"
    code: Mapped[str] = mapped_column(String(80), unique=True)
    description: Mapped[str] = mapped_column(String(300))


class Role(PK, Base):
    __tablename__ = "roles"
    code: Mapped[e.RoleCode] = enum_col(e.RoleCode, unique=True)
    name: Mapped[str] = mapped_column(String(80))
    description: Mapped[str] = mapped_column(String(300))
    permissions: Mapped[list[Permission]] = relationship(secondary=role_permissions, lazy="selectin")


class User(PK, Stamps, SoftDelete, Base):
    __tablename__ = "users"
    email: Mapped[str] = mapped_column(String(200), unique=True)
    full_name: Mapped[str] = mapped_column(String(160))
    password_hash: Mapped[str] = mapped_column(String(300))
    role_id: Mapped[uuid.UUID] = fk("roles.id")
    organisation_id: Mapped[uuid.UUID | None] = fk("organisations.id", nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    failed_logins: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    locked_until: Mapped[datetime | None] = mapped_column(TS)
    last_login_at: Mapped[datetime | None] = mapped_column(TS)
    token_version: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    visitor_key: Mapped[str | None] = mapped_column(String(64), index=True)  # which browser on the public link entered this (a one-way fingerprint)
    role: Mapped[Role] = relationship(lazy="joined")
    organisation: Mapped[Organisation | None] = relationship(lazy="joined")

    def can(self, code: str) -> bool:
        return any(p.code == code for p in self.role.permissions)


class Worker(PK, Stamps, SoftDelete, Base):
    __tablename__ = "workers"
    ledger_id: Mapped[str] = mapped_column(String(24), unique=True)
    is_pseudonymous: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    alias: Mapped[str | None] = mapped_column(EncryptedText)
    full_name: Mapped[str | None] = mapped_column(EncryptedText)
    phone: Mapped[str | None] = mapped_column(EncryptedText)
    cnic: Mapped[str | None] = mapped_column(EncryptedText)
    exact_location: Mapped[str | None] = mapped_column(EncryptedText)
    safe_contact: Mapped[str] = mapped_column(String(40), default="DO_NOT_CONTACT", server_default="DO_NOT_CONTACT")
    approx_age: Mapped[int | None] = mapped_column(Integer)
    preferred_language: Mapped[e.Language] = enum_col(e.Language)
    identity_status: Mapped[e.IdentityStatus] = enum_col(e.IdentityStatus, default=e.IdentityStatus.IDENTITY_NOT_PROVIDED)
    identity_note: Mapped[str | None] = mapped_column(EncryptedText)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))


# --------------------------------------------------------------------------- cases and complaints


class Case(PK, Stamps, SoftDelete, Base):
    __tablename__ = "cases"
    __table_args__ = (Index("ix_cases_status_priority", "status", "priority_level"),)
    reference: Mapped[str] = mapped_column(String(24), unique=True)
    access_code_hash: Mapped[str] = mapped_column(String(300))
    worker_id: Mapped[uuid.UUID] = fk("workers.id")
    organisation_id: Mapped[uuid.UUID | None] = fk("organisations.id", nullable=True)
    assigned_to_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    status: Mapped[e.CaseStatus] = enum_col(e.CaseStatus, default=e.CaseStatus.SUBMITTED)
    priority_level: Mapped[e.PriorityLevel] = enum_col(e.PriorityLevel, default=e.PriorityLevel.NOT_ASSESSED)
    priority_score: Mapped[Decimal | None] = mapped_column(Numeric(5, 1))
    immediate_danger: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    work_type: Mapped[str | None] = mapped_column(String(60))
    district: Mapped[str | None] = mapped_column(String(80), index=True)
    wants_legal_help: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    submitted_at: Mapped[datetime] = mapped_column(TS, server_default=func.now(), index=True)
    closed_at: Mapped[datetime | None] = mapped_column(TS)
    closure_reason: Mapped[str | None] = mapped_column(EncryptedText)
    retention_review_on: Mapped[date | None] = mapped_column(Date)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    visitor_key: Mapped[str | None] = mapped_column(String(64), index=True)  # which browser on the public link entered this (a one-way fingerprint)
    protected_at: Mapped[datetime | None] = mapped_column(TS)  # set by a safety alert: names and place only for the people who act on it
    worker: Mapped[Worker] = relationship(lazy="joined")
    assigned_to: Mapped[User | None] = relationship(lazy="joined")
    complaint: Mapped[Complaint | None] = relationship(back_populates="case", uselist=False)


class CaseStatusHistory(PK, Base):
    __tablename__ = "case_status_history"
    case_id: Mapped[uuid.UUID] = fk("cases.id", ondelete="CASCADE")
    from_status: Mapped[str | None] = mapped_column(String(48))
    to_status: Mapped[str] = mapped_column(String(48))
    actor_label: Mapped[str] = mapped_column(String(160))
    note: Mapped[str | None] = mapped_column(EncryptedText)
    at: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class CaseNote(PK, Stamps, Base):
    __tablename__ = "case_notes"
    case_id: Mapped[uuid.UUID] = fk("cases.id", ondelete="CASCADE")
    author_id: Mapped[uuid.UUID] = fk("users.id")
    visibility: Mapped[str] = mapped_column(String(20), default="OPERATIONS")  # OPERATIONS | LEGAL
    body: Mapped[str] = mapped_column(EncryptedText)
    author: Mapped[User] = relationship(lazy="joined")


class IntakeSession(PK, Stamps, Base):
    __tablename__ = "intake_sessions"
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    language: Mapped[e.Language] = enum_col(e.Language)
    status: Mapped[str] = mapped_column(String(20), default="OPEN")  # OPEN | SUBMITTED | ABANDONED
    danger_flag: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    channel: Mapped[str] = mapped_column(String(20), default="WEB", server_default="WEB")  # WEB | STAFF_ASSISTED
    case_id: Mapped[uuid.UUID | None] = fk("cases.id", nullable=True, ondelete="CASCADE")
    expires_at: Mapped[datetime] = mapped_column(TS)
    visitor_key: Mapped[str | None] = mapped_column(String(64), index=True)  # which browser on the public link entered this (a one-way fingerprint)
    answers: Mapped[list[IntakeAnswer]] = relationship(back_populates="session", order_by="IntakeAnswer.answered_at",
                                                       cascade="all, delete-orphan")


class IntakeAnswer(PK, Base):
    __tablename__ = "intake_answers"
    session_id: Mapped[uuid.UUID] = fk("intake_sessions.id", ondelete="CASCADE")
    question_key: Mapped[str] = mapped_column(String(60))
    question_shown: Mapped[str] = mapped_column(Text)
    original_answer: Mapped[str | None] = mapped_column(EncryptedText)
    choice: Mapped[str | None] = mapped_column(EncryptedText)
    normalised: Mapped[dict[str, Any]] = mapped_column(EncryptedJSON, default=dict)
    input_method: Mapped[str] = mapped_column(String(20), default="TEXT")  # TEXT | CHOICE | VOICE | STORY | SKIPPED | DONT_KNOW
    is_correction: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    superseded: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    answered_at: Mapped[datetime] = mapped_column(TS, server_default=func.clock_timestamp())
    session: Mapped[IntakeSession] = relationship(back_populates="answers")


class Complaint(PK, Stamps, Base):
    """The original statement is never overwritten; translations, corrections and summaries sit beside it."""
    __tablename__ = "complaints"
    case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"), unique=True)
    language: Mapped[e.Language] = enum_col(e.Language)
    channel: Mapped[str] = mapped_column(String(20), default="WEB")
    original_statement: Mapped[str | None] = mapped_column(EncryptedText)
    translation_en: Mapped[str | None] = mapped_column(EncryptedText)
    translation_status: Mapped[str] = mapped_column(String(40), default="NOT_NEEDED")
    ai_summary: Mapped[str | None] = mapped_column(EncryptedText)  # in the worker's language, as shown to them
    ai_summary_en: Mapped[str | None] = mapped_column(EncryptedText)
    summary_method: Mapped[str] = mapped_column(String(40), default="TEMPLATE")
    worker_correction_note: Mapped[str | None] = mapped_column(EncryptedText)
    worker_confirmed_at: Mapped[datetime | None] = mapped_column(TS)
    structured: Mapped[dict[str, Any]] = mapped_column(EncryptedJSON, default=dict)
    missing_information: Mapped[list[Any]] = mapped_column(EncryptedJSON, default=list)
    case: Mapped[Case] = relationship(back_populates="complaint")


# --------------------------------------------------------------------------- employment


class EmploymentHistory(PK, Stamps, Base):
    __tablename__ = "employment_histories"
    case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"), unique=True)
    work_type: Mapped[str | None] = mapped_column(String(60))
    start_earliest: Mapped[date | None] = mapped_column(Date)
    start_latest: Mapped[date | None] = mapped_column(Date)
    start_precision: Mapped[e.DatePrecision] = enum_col(e.DatePrecision, default=e.DatePrecision.UNKNOWN)
    uncertainty: Mapped[str | None] = mapped_column(Text)
    clues: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    suggested_questions: Mapped[list[Any]] = mapped_column(JSONB, default=list)


class EmploymentTimelineEvent(PK, Stamps, Base):
    __tablename__ = "employment_timeline_events"
    __table_args__ = (CheckConstraint("date_earliest IS NULL OR date_latest IS NULL OR date_earliest <= date_latest",
                                      name="date_order"),)
    case_id: Mapped[uuid.UUID] = fk("cases.id", ondelete="CASCADE")
    history_id: Mapped[uuid.UUID | None] = fk("employment_histories.id", ondelete="CASCADE", nullable=True)
    event_type: Mapped[str] = mapped_column(String(40))
    description: Mapped[str] = mapped_column(EncryptedText)
    date_earliest: Mapped[date | None] = mapped_column(Date)
    date_latest: Mapped[date | None] = mapped_column(Date)
    date_precision: Mapped[e.DatePrecision] = enum_col(e.DatePrecision, default=e.DatePrecision.UNKNOWN)
    source_type: Mapped[e.SourceType] = enum_col(e.SourceType)
    source_detail: Mapped[str | None] = mapped_column(EncryptedText)
    uncertainty: Mapped[str] = mapped_column(EncryptedText, default="")
    verification_status: Mapped[e.EventVerification] = enum_col(e.EventVerification, default=e.EventVerification.UNVERIFIED)
    reviewer_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    reviewer_notes: Mapped[str | None] = mapped_column(EncryptedText)
    generated_by_agent: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))


# --------------------------------------------------------------------------- evidence


class EvidenceDocument(PK, Stamps, SoftDelete, Base):
    __tablename__ = "evidence_documents"
    case_id: Mapped[uuid.UUID | None] = fk("cases.id", ondelete="CASCADE", nullable=True)
    intake_session_id: Mapped[uuid.UUID | None] = fk("intake_sessions.id", ondelete="SET NULL", nullable=True)
    kind: Mapped[e.EvidenceKind] = enum_col(e.EvidenceKind, default=e.EvidenceKind.OTHER)
    original_filename: Mapped[str] = mapped_column(EncryptedText)
    storage_key: Mapped[str] = mapped_column(String(80), unique=True)
    mime_type: Mapped[str] = mapped_column(String(80))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64), index=True)
    uploaded_by_kind: Mapped[e.ActorKind] = enum_col(e.ActorKind)
    uploaded_by_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    language_hint: Mapped[str | None] = mapped_column(String(10))
    is_handwritten: Mapped[bool | None] = mapped_column(Boolean)
    page_number: Mapped[int | None] = mapped_column(Integer)
    total_pages: Mapped[int | None] = mapped_column(Integer)
    status: Mapped[e.EvidenceStatus] = enum_col(e.EvidenceStatus, default=e.EvidenceStatus.RECEIVED)
    issues: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    approved_for_legal: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    approved_by_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    transcript: Mapped[str | None] = mapped_column(EncryptedText)
    transcript_method: Mapped[str | None] = mapped_column(String(40))
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    extractions: Mapped[list[OcrExtraction]] = relationship(back_populates="evidence", cascade="all, delete-orphan",
                                                           order_by="OcrExtraction.created_at")


class OcrExtraction(PK, Stamps, Base):
    __tablename__ = "ocr_extractions"
    evidence_id: Mapped[uuid.UUID] = fk("evidence_documents.id", ondelete="CASCADE")
    engine: Mapped[str] = mapped_column(String(60))
    is_mock: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    languages: Mapped[str] = mapped_column(String(60))
    raw_text: Mapped[str] = mapped_column(EncryptedText)
    corrected_text: Mapped[str | None] = mapped_column(EncryptedText)
    mean_confidence: Mapped[Decimal | None] = mapped_column(Numeric(5, 1))
    parsed: Mapped[dict[str, Any]] = mapped_column(EncryptedJSON, default=dict)
    review_state: Mapped[e.ReviewState] = enum_col(e.ReviewState, default=e.ReviewState.UNREVIEWED)
    reviewed_by_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(TS)
    evidence: Mapped[EvidenceDocument] = relationship(back_populates="extractions")


class WitnessStatement(PK, Stamps, Base):
    __tablename__ = "witness_statements"
    __table_args__ = (CheckConstraint("consent_given", name="consent_required"),
                      CheckConstraint("safety_assessed", name="safety_required"))
    case_id: Mapped[uuid.UUID] = fk("cases.id", ondelete="CASCADE")
    witness_alias: Mapped[str] = mapped_column(EncryptedText)
    relationship_to_worker: Mapped[str] = mapped_column(String(40))  # FAMILY | CO_WORKER | NEIGHBOUR | EMPLOYER_SIDE | OTHER
    is_independent: Mapped[bool] = mapped_column(Boolean)
    consent_given: Mapped[bool] = mapped_column(Boolean)
    safety_assessed: Mapped[bool] = mapped_column(Boolean)
    statement: Mapped[str] = mapped_column(EncryptedText)
    topic: Mapped[e.ClaimCategory | None] = enum_col(e.ClaimCategory, nullable=True)
    relation: Mapped[e.SourceRelation | None] = enum_col(e.SourceRelation, nullable=True)
    value_amount: Mapped[Decimal | None] = mapped_column(Money)
    value_year: Mapped[int | None] = mapped_column(Integer)
    recorded_by_id: Mapped[uuid.UUID] = fk("users.id")


# --------------------------------------------------------------------------- claims


class Claim(PK, Stamps, Base):
    __tablename__ = "claims"
    __table_args__ = (
        CheckConstraint("status <> 'DISPROVED' OR reviewed_by_id IS NOT NULL", name="disproved_needs_human"),
        Index("ix_claims_case_category", "case_id", "category"),
    )
    case_id: Mapped[uuid.UUID] = fk("cases.id", ondelete="CASCADE")
    category: Mapped[e.ClaimCategory] = enum_col(e.ClaimCategory)
    original_wording: Mapped[str] = mapped_column(EncryptedText)
    original_language: Mapped[e.Language] = enum_col(e.Language)
    normalised_text: Mapped[str] = mapped_column(EncryptedText)
    value_amount: Mapped[Decimal | None] = mapped_column(Money)
    value_unit: Mapped[str | None] = mapped_column(String(40))
    date_earliest: Mapped[date | None] = mapped_column(Date)
    date_latest: Mapped[date | None] = mapped_column(Date)
    reported_by: Mapped[e.SourceType] = enum_col(e.SourceType, default=e.SourceType.WORKER_INTERVIEW)
    reported_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    status: Mapped[e.ClaimStatus] = enum_col(e.ClaimStatus, default=e.ClaimStatus.UNVERIFIED)
    proposed_status: Mapped[e.ClaimStatus | None] = enum_col(e.ClaimStatus, nullable=True)
    rationale: Mapped[str | None] = mapped_column(EncryptedText)
    unknowns: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    next_steps: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    reviewed_by_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(TS)
    reviewer_comment: Mapped[str | None] = mapped_column(EncryptedText)
    generated_key: Mapped[str | None] = mapped_column(String(80))
    reviewed_by: Mapped[User | None] = relationship(lazy="joined")
    sources: Mapped[list[ClaimSource]] = relationship(back_populates="claim", cascade="all, delete-orphan",
                                                      order_by="ClaimSource.created_at")
    assessments: Mapped[list[ClaimVerificationAssessment]] = relationship(
        back_populates="claim", cascade="all, delete-orphan", order_by="ClaimVerificationAssessment.at")


class ClaimSource(PK, Stamps, Base):
    __tablename__ = "claim_sources"
    claim_id: Mapped[uuid.UUID] = fk("claims.id", ondelete="CASCADE")
    source_type: Mapped[e.SourceType] = enum_col(e.SourceType)
    relation: Mapped[e.SourceRelation] = enum_col(e.SourceRelation)
    is_independent: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    human_confirmed: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    description: Mapped[str] = mapped_column(EncryptedText)
    value_amount: Mapped[Decimal | None] = mapped_column(Money)
    value_text: Mapped[str | None] = mapped_column(EncryptedText)
    evidence_id: Mapped[uuid.UUID | None] = fk("evidence_documents.id", nullable=True)
    witness_id: Mapped[uuid.UUID | None] = fk("witness_statements.id", nullable=True, ondelete="CASCADE")
    added_by_kind: Mapped[e.ActorKind] = enum_col(e.ActorKind, default=e.ActorKind.AGENT)
    claim: Mapped[Claim] = relationship(back_populates="sources")


class ClaimVerificationAssessment(PK, Base):
    """Append-only change history for every claim."""
    __tablename__ = "claim_verification_assessments"
    claim_id: Mapped[uuid.UUID] = fk("claims.id", ondelete="CASCADE")
    at: Mapped[datetime] = mapped_column(TS, server_default=func.clock_timestamp())
    actor_kind: Mapped[e.ActorKind] = enum_col(e.ActorKind)
    actor_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    actor_label: Mapped[str] = mapped_column(String(160))
    previous_status: Mapped[str | None] = mapped_column(String(48))
    new_status: Mapped[str] = mapped_column(String(48))
    is_proposal: Mapped[bool] = mapped_column(Boolean)
    methods: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    rationale: Mapped[str] = mapped_column(EncryptedText)
    claim: Mapped[Claim] = relationship(back_populates="assessments")


class EvidenceConflict(PK, Stamps, Base):
    __tablename__ = "evidence_conflicts"
    case_id: Mapped[uuid.UUID] = fk("cases.id", ondelete="CASCADE")
    topic: Mapped[e.ClaimCategory] = enum_col(e.ClaimCategory)
    title: Mapped[str] = mapped_column(String(200))
    accounts: Mapped[list[Any]] = mapped_column(EncryptedJSON, default=list)
    summary: Mapped[str] = mapped_column(EncryptedText)
    possible_explanations: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    questions: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    safe_steps: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    status: Mapped[e.ConflictStatus] = enum_col(e.ConflictStatus, default=e.ConflictStatus.OPEN)
    resolution_note: Mapped[str | None] = mapped_column(EncryptedText)
    resolved_by_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(TS)


# --------------------------------------------------------------------------- money


class DebtRecord(PK, Stamps, Base):
    __tablename__ = "debt_records"
    case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"), unique=True)
    worker_reported_advance: Mapped[Decimal | None] = mapped_column(Money)
    worker_reported_balance: Mapped[Decimal | None] = mapped_column(Money)
    currency: Mapped[str] = mapped_column(String(3), default="PKR", server_default="PKR")


class DebtTransaction(PK, Stamps, Base):
    __tablename__ = "debt_transactions"
    __table_args__ = (CheckConstraint("amount >= 0", name="amount_non_negative"),)
    case_id: Mapped[uuid.UUID] = fk("cases.id", ondelete="CASCADE")
    debt_record_id: Mapped[uuid.UUID] = fk("debt_records.id", ondelete="CASCADE")
    evidence_id: Mapped[uuid.UUID | None] = fk("evidence_documents.id", nullable=True)
    line_no: Mapped[int | None] = mapped_column(Integer)
    txn_date: Mapped[date | None] = mapped_column(Date)
    date_text: Mapped[str | None] = mapped_column(String(80))
    kind: Mapped[e.TxnKind] = enum_col(e.TxnKind)
    amount: Mapped[Decimal] = mapped_column(Money)
    description: Mapped[str] = mapped_column(EncryptedText)
    source: Mapped[e.DataSource] = enum_col(e.DataSource)
    review_state: Mapped[e.ReviewState] = enum_col(e.ReviewState, default=e.ReviewState.UNREVIEWED)
    original_values: Mapped[dict[str, Any] | None] = mapped_column(EncryptedJSON)
    worker_says: Mapped[str | None] = mapped_column(String(10))  # RIGHT | WRONG: the worker's own check of the reading
    needs_check: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))  # unclear or handwritten number
    reviewed_by_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)


class WageRecord(PK, Stamps, Base):
    __tablename__ = "wage_records"
    case_id: Mapped[uuid.UUID] = fk("cases.id", ondelete="CASCADE")
    rate_amount: Mapped[Decimal] = mapped_column(Money)
    rate_unit: Mapped[str] = mapped_column(String(30))
    units_worked: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    amount_paid: Mapped[Decimal | None] = mapped_column(Money)
    period_text: Mapped[str | None] = mapped_column(EncryptedText)
    source: Mapped[e.DataSource] = enum_col(e.DataSource)
    note: Mapped[str | None] = mapped_column(EncryptedText)


class FinancialAnalysis(PK, Base):
    __tablename__ = "financial_analyses"
    case_id: Mapped[uuid.UUID] = fk("cases.id", ondelete="CASCADE")
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.clock_timestamp())
    method_version: Mapped[str] = mapped_column(String(20))
    inputs: Mapped[dict[str, Any]] = mapped_column(JSONB)
    results: Mapped[dict[str, Any]] = mapped_column(JSONB)
    discrepancies: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    has_discrepancy: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))


class PriorityAssessment(PK, Base):
    __tablename__ = "priority_assessments"
    case_id: Mapped[uuid.UUID] = fk("cases.id", ondelete="CASCADE")
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.clock_timestamp())
    score: Mapped[Decimal] = mapped_column(Numeric(5, 1))
    level: Mapped[e.PriorityLevel] = enum_col(e.PriorityLevel)
    urgent_human_review: Mapped[bool] = mapped_column(Boolean, default=False)
    factors: Mapped[list[Any]] = mapped_column(JSONB)
    weights: Mapped[dict[str, Any]] = mapped_column(JSONB)
    explanation: Mapped[str] = mapped_column(EncryptedText)
    overridden_by_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    override_reason: Mapped[str | None] = mapped_column(EncryptedText)


# --------------------------------------------------------------------------- legal


class LegalReference(PK, Stamps, Base):
    """One provision = one searchable record. exact_text is only ever filled by the official-source importer."""
    __tablename__ = "legal_references"
    __table_args__ = (UniqueConstraint("act_code", "section"),
                      CheckConstraint("text_status = 'SUMMARY_ONLY' OR (exact_text IS NOT NULL AND source_sha256 IS NOT NULL)",
                                      name="exact_text_needs_source"))
    act_code: Mapped[str] = mapped_column(String(40), index=True)
    act_name: Mapped[str] = mapped_column(String(250))
    jurisdiction: Mapped[str] = mapped_column(String(60))
    section: Mapped[str] = mapped_column(String(40))
    heading: Mapped[str] = mapped_column(String(250))
    summary: Mapped[str] = mapped_column(Text)
    exact_text: Mapped[str | None] = mapped_column(Text)
    text_status: Mapped[e.KbTextStatus] = enum_col(e.KbTextStatus, default=e.KbTextStatus.SUMMARY_ONLY)
    status: Mapped[e.KbStatus] = enum_col(e.KbStatus)
    status_note: Mapped[str | None] = mapped_column(Text)
    source_url: Mapped[str] = mapped_column(String(500))
    alt_source_urls: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    issuing_authority: Mapped[str] = mapped_column(String(200))
    effective_date: Mapped[date | None] = mapped_column(Date)
    amendment_history: Mapped[str | None] = mapped_column(Text)
    document_version: Mapped[str] = mapped_column(String(200))
    last_verified_on: Mapped[date | None] = mapped_column(Date)
    retrieved_at: Mapped[datetime | None] = mapped_column(TS)
    source_sha256: Mapped[str | None] = mapped_column(String(64))
    topics: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    keywords: Mapped[str] = mapped_column(Text, default="")

    @property
    def citation(self) -> str:
        return f"{self.act_name}, {self.section}"


class LegalReferral(PK, Stamps, Base):
    __tablename__ = "legal_referrals"
    __table_args__ = (Index("ix_legal_referrals_status_due", "status", "due_at"),)
    case_id: Mapped[uuid.UUID] = fk("cases.id", ondelete="CASCADE")
    status: Mapped[e.ReferralStatus] = enum_col(e.ReferralStatus, default=e.ReferralStatus.NEW_REFERRAL)
    referred_at: Mapped[datetime] = mapped_column(TS)
    referred_by_id: Mapped[uuid.UUID] = fk("users.id")
    current_lawyer_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    share_identity: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    brief: Mapped[dict[str, Any]] = mapped_column(EncryptedJSON, default=dict)
    acknowledged_at: Mapped[datetime | None] = mapped_column(TS)
    last_meaningful_action_at: Mapped[datetime | None] = mapped_column(TS)
    sla_days: Mapped[int] = mapped_column(Integer, default=7)
    due_at: Mapped[datetime | None] = mapped_column(TS)
    overdue_since: Mapped[datetime | None] = mapped_column(TS)
    escalation_level: Mapped[int] = mapped_column(Integer, default=0, server_default=text("0"))
    closed_at: Mapped[datetime | None] = mapped_column(TS)
    closure_note: Mapped[str | None] = mapped_column(EncryptedText)
    case: Mapped[Case] = relationship(lazy="joined")
    current_lawyer: Mapped[User | None] = relationship(foreign_keys=[current_lawyer_id], lazy="joined")
    referred_by: Mapped[User] = relationship(foreign_keys=[referred_by_id], lazy="joined")


class LawyerAssignment(PK, Base):
    __tablename__ = "lawyer_assignments"
    __table_args__ = (Index("uq_one_active_lawyer", "referral_id", unique=True, postgresql_where=text("ended_at IS NULL")),)
    referral_id: Mapped[uuid.UUID] = fk("legal_referrals.id", ondelete="CASCADE")
    lawyer_id: Mapped[uuid.UUID] = fk("users.id")
    assigned_by_id: Mapped[uuid.UUID] = fk("users.id")
    assigned_at: Mapped[datetime] = mapped_column(TS)
    acknowledged_at: Mapped[datetime | None] = mapped_column(TS)
    ended_at: Mapped[datetime | None] = mapped_column(TS)
    end_reason: Mapped[str | None] = mapped_column(EncryptedText)
    lawyer: Mapped[User] = relationship(foreign_keys=[lawyer_id], lazy="joined")


class LegalDraft(PK, Stamps, Base):
    __tablename__ = "legal_drafts"
    __table_args__ = (CheckConstraint("status <> 'APPROVED' OR approved_by_id IS NOT NULL", name="approval_needs_human"),)
    case_id: Mapped[uuid.UUID] = fk("cases.id", ondelete="CASCADE")
    referral_id: Mapped[uuid.UUID | None] = fk("legal_referrals.id", ondelete="CASCADE", nullable=True)
    kind: Mapped[e.DraftKind] = enum_col(e.DraftKind)
    title: Mapped[str] = mapped_column(String(250))
    body: Mapped[str] = mapped_column(EncryptedText)
    version: Mapped[int] = mapped_column(Integer, default=1)
    parent_id: Mapped[uuid.UUID | None] = fk("legal_drafts.id", nullable=True)
    citations: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    quality_findings: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    status: Mapped[e.DraftStatus] = enum_col(e.DraftStatus, default=e.DraftStatus.DRAFT)
    created_by_kind: Mapped[e.ActorKind] = enum_col(e.ActorKind)
    created_by_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    approved_by_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(TS)
    approval_comment: Mapped[str | None] = mapped_column(EncryptedText)
    approved_by: Mapped[User | None] = relationship(foreign_keys=[approved_by_id], lazy="joined")


class LegalDocument(PK, Stamps, SoftDelete, Base):
    __tablename__ = "legal_documents"
    referral_id: Mapped[uuid.UUID] = fk("legal_referrals.id", ondelete="CASCADE")
    title: Mapped[str] = mapped_column(String(250))
    kind: Mapped[str] = mapped_column(String(60))
    storage_key: Mapped[str] = mapped_column(String(80), unique=True)
    mime_type: Mapped[str] = mapped_column(String(80))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    uploaded_by_id: Mapped[uuid.UUID] = fk("users.id")


class LegalReview(PK, Base):
    __tablename__ = "legal_reviews"
    referral_id: Mapped[uuid.UUID] = fk("legal_referrals.id", ondelete="CASCADE")
    lawyer_id: Mapped[uuid.UUID] = fk("users.id")
    at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    review_type: Mapped[str] = mapped_column(String(60))
    determinations: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    conclusion: Mapped[str] = mapped_column(EncryptedText)
    lawyer: Mapped[User] = relationship(lazy="joined")


class LawyerActionLog(PK, Base):
    __tablename__ = "lawyer_action_logs"
    referral_id: Mapped[uuid.UUID] = fk("legal_referrals.id", ondelete="CASCADE")
    actor_id: Mapped[uuid.UUID] = fk("users.id")
    action: Mapped[e.LawyerAction] = enum_col(e.LawyerAction)
    is_meaningful: Mapped[bool] = mapped_column(Boolean)
    details: Mapped[str] = mapped_column(EncryptedText)
    at: Mapped[datetime] = mapped_column(TS)
    actor: Mapped[User] = relationship(lazy="joined")


class LegalFollowup(PK, Stamps, Base):
    __tablename__ = "legal_followups"
    referral_id: Mapped[uuid.UUID] = fk("legal_referrals.id", ondelete="CASCADE")
    due_on: Mapped[date] = mapped_column(Date, index=True)
    purpose: Mapped[str] = mapped_column(EncryptedText)
    completed_at: Mapped[datetime | None] = mapped_column(TS)
    created_by_id: Mapped[uuid.UUID] = fk("users.id")


class EscalationRecord(PK, Stamps, Base):
    __tablename__ = "escalation_records"
    # one record per level for each period of silence; a new period starts whenever the lawyer acts
    __table_args__ = (UniqueConstraint("referral_id", "silent_since", "level"),)
    silent_since: Mapped[datetime] = mapped_column(TS)
    referral_id: Mapped[uuid.UUID] = fk("legal_referrals.id", ondelete="CASCADE")
    assignment_id: Mapped[uuid.UUID | None] = fk("lawyer_assignments.id", nullable=True)
    level: Mapped[int] = mapped_column(Integer)
    raised_at: Mapped[datetime] = mapped_column(TS)
    reason: Mapped[str] = mapped_column(EncryptedText)
    recommendations: Mapped[list[Any]] = mapped_column(JSONB)
    brief: Mapped[str] = mapped_column(EncryptedText)
    status: Mapped[e.EscalationStatus] = enum_col(e.EscalationStatus, default=e.EscalationStatus.RECOMMENDED)
    chosen_pathway: Mapped[str | None] = mapped_column(String(60))
    decided_by_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(TS)
    decision_note: Mapped[str | None] = mapped_column(EncryptedText)
    decided_by: Mapped[User | None] = relationship(lazy="joined")


class CourtFilingRecord(PK, Stamps, Base):
    """Records what people did outside the system. Azad Ledger Agent itself never transmits a filing."""
    __tablename__ = "court_filing_records"
    __table_args__ = (
        CheckConstraint("status NOT IN ('APPROVED_FOR_SUBMISSION','CONFIRMED_SUBMITTED') OR "
                        "(approved_by_id IS NOT NULL AND consent_id IS NOT NULL)", name="approval_and_consent"),
        CheckConstraint("status <> 'CONFIRMED_SUBMITTED' OR (confirmed_by_id IS NOT NULL AND filed_on IS NOT NULL)",
                        name="confirmation_by_person"),
    )
    referral_id: Mapped[uuid.UUID] = fk("legal_referrals.id", ondelete="CASCADE")
    draft_id: Mapped[uuid.UUID] = fk("legal_drafts.id")
    recipient_type: Mapped[e.RecipientType] = enum_col(e.RecipientType)
    recipient_name: Mapped[str] = mapped_column(String(250))
    procedure_type: Mapped[str] = mapped_column(String(120))
    status: Mapped[e.FilingStatus] = enum_col(e.FilingStatus, default=e.FilingStatus.PROPOSED)
    determinations: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    consent_id: Mapped[uuid.UUID | None] = fk("consent_records.id", nullable=True)
    proposed_by_id: Mapped[uuid.UUID] = fk("users.id")
    approved_by_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    approved_at: Mapped[datetime | None] = mapped_column(TS)
    approval_comment: Mapped[str | None] = mapped_column(EncryptedText)
    confirmed_by_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(TS)
    filed_on: Mapped[date | None] = mapped_column(Date)
    filing_number: Mapped[str | None] = mapped_column(String(120))
    proposed_by: Mapped[User] = relationship(foreign_keys=[proposed_by_id], lazy="joined")
    approved_by: Mapped[User | None] = relationship(foreign_keys=[approved_by_id], lazy="joined")
    confirmed_by: Mapped[User | None] = relationship(foreign_keys=[confirmed_by_id], lazy="joined")


# --------------------------------------------------------------------------- review, rehabilitation, notifications


class HumanReview(PK, Stamps, Base):
    __tablename__ = "human_reviews"
    __table_args__ = (Index("ix_human_reviews_status_type", "status", "review_type"),)
    case_id: Mapped[uuid.UUID] = fk("cases.id", ondelete="CASCADE")
    review_type: Mapped[e.ReviewType] = enum_col(e.ReviewType)
    status: Mapped[e.ReviewStatus] = enum_col(e.ReviewStatus, default=e.ReviewStatus.PENDING)
    title: Mapped[str] = mapped_column(String(250))
    reason: Mapped[str] = mapped_column(EncryptedText)
    requested_by: Mapped[str] = mapped_column(String(80))
    context: Mapped[dict[str, Any]] = mapped_column(EncryptedJSON, default=dict)
    workflow_run_id: Mapped[uuid.UUID | None] = fk("workflow_runs.id", nullable=True, ondelete="SET NULL")
    decided_by_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    decided_at: Mapped[datetime | None] = mapped_column(TS)
    comment: Mapped[str | None] = mapped_column(EncryptedText)
    decided_by: Mapped[User | None] = relationship(lazy="joined")
    case: Mapped[Case] = relationship(lazy="joined")


class RehabilitationPlan(PK, Stamps, Base):
    __tablename__ = "rehabilitation_plans"
    case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"), unique=True)
    summary: Mapped[str] = mapped_column(Text)
    disclaimer: Mapped[str] = mapped_column(Text)
    tasks: Mapped[list[RehabilitationTask]] = relationship(back_populates="plan", cascade="all, delete-orphan",
                                                           order_by="RehabilitationTask.created_at")


class RehabilitationTask(PK, Stamps, Base):
    __tablename__ = "rehabilitation_tasks"
    __table_args__ = (UniqueConstraint("plan_id", "template_key"),)
    plan_id: Mapped[uuid.UUID] = fk("rehabilitation_plans.id", ondelete="CASCADE")
    template_key: Mapped[str] = mapped_column(String(60))
    category: Mapped[e.RehabCategory] = enum_col(e.RehabCategory)
    title: Mapped[str] = mapped_column(String(250))
    description: Mapped[str] = mapped_column(Text)
    status: Mapped[e.TaskStatus] = enum_col(e.TaskStatus, default=e.TaskStatus.NOT_STARTED)
    due_on: Mapped[date | None] = mapped_column(Date)
    assigned_to_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    outcome_note: Mapped[str | None] = mapped_column(EncryptedText)
    completed_at: Mapped[datetime | None] = mapped_column(TS)
    entry_id: Mapped[uuid.UUID | None] = fk("directory_entries.id", nullable=True)
    entry: Mapped[DirectoryEntry | None] = relationship(lazy="joined")
    plan: Mapped[RehabilitationPlan] = relationship(back_populates="tasks")
    assigned_to: Mapped[User | None] = relationship(lazy="joined")


class Notification(PK, Base):
    __tablename__ = "notifications"
    __table_args__ = (UniqueConstraint("user_id", "dedupe_key"),)
    user_id: Mapped[uuid.UUID] = fk("users.id", ondelete="CASCADE")
    case_id: Mapped[uuid.UUID | None] = fk("cases.id", ondelete="CASCADE", nullable=True)
    referral_id: Mapped[uuid.UUID | None] = fk("legal_referrals.id", ondelete="CASCADE", nullable=True)
    kind: Mapped[str] = mapped_column(String(60))
    severity: Mapped[e.Severity] = enum_col(e.Severity, default=e.Severity.INFO)
    title: Mapped[str] = mapped_column(String(250))
    body: Mapped[str] = mapped_column(Text)
    dedupe_key: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now())
    read_at: Mapped[datetime | None] = mapped_column(TS)


# --------------------------------------------------------------------------- lawyers who apply, organisations, follow-ups


class LawyerApplication(PK, Stamps, Base):
    """A lawyer applies online. Nobody becomes a lawyer in this system until an administrator has checked the licence and approved."""
    __tablename__ = "lawyer_applications"
    __table_args__ = (CheckConstraint("status <> 'APPROVED' OR decided_by_id IS NOT NULL", name="approval_by_person"),)
    reference: Mapped[str] = mapped_column(String(24), unique=True)
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    status: Mapped[e.ApplicationStatus] = enum_col(e.ApplicationStatus, default=e.ApplicationStatus.DRAFT, index=True)
    email: Mapped[str | None] = mapped_column(String(200), index=True)
    password_hash: Mapped[str | None] = mapped_column(String(300))
    full_name: Mapped[str | None] = mapped_column(EncryptedText)
    district: Mapped[str | None] = mapped_column(String(80))
    districts_served: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    practice_areas: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    languages: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    years_in_practice: Mapped[int | None] = mapped_column(Integer)
    capacity: Mapped[int] = mapped_column(Integer, default=3, server_default=text("3"))
    licence_valid_until: Mapped[date | None] = mapped_column(Date)
    details: Mapped[str] = mapped_column(EncryptedText)  # JSON: contact, licence, education, work experience, references, declarations
    checks: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)  # what the administrator ticked before approving
    submitted_at: Mapped[datetime | None] = mapped_column(TS)
    decided_at: Mapped[datetime | None] = mapped_column(TS)
    decided_by_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    decision_note: Mapped[str | None] = mapped_column(EncryptedText)
    user_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    visitor_key: Mapped[str | None] = mapped_column(String(64), index=True)  # which browser on the public link entered this (a one-way fingerprint)
    decided_by: Mapped[User | None] = relationship(foreign_keys=[decided_by_id], lazy="joined")
    files: Mapped[list[LawyerApplicationFile]] = relationship(back_populates="application", cascade="all, delete-orphan", order_by="LawyerApplicationFile.created_at")


class LawyerApplicationFile(PK, Stamps, Base):
    __tablename__ = "lawyer_application_files"
    application_id: Mapped[uuid.UUID] = fk("lawyer_applications.id", ondelete="CASCADE")
    kind: Mapped[e.ApplicationFileKind] = enum_col(e.ApplicationFileKind)
    original_filename: Mapped[str] = mapped_column(EncryptedText)
    storage_key: Mapped[str] = mapped_column(String(80), unique=True)
    mime_type: Mapped[str] = mapped_column(String(80))
    size_bytes: Mapped[int] = mapped_column(Integer)
    sha256: Mapped[str] = mapped_column(String(64))
    text_read: Mapped[str | None] = mapped_column(EncryptedText)
    application: Mapped[LawyerApplication] = relationship(back_populates="files")


class DirectoryEntry(PK, Stamps, SoftDelete, Base):
    """One office of an organisation, a shelter, a helpline, a course or a job. Public contact details only, always with where they came from."""
    __tablename__ = "directory_entries"
    __table_args__ = (Index("ix_directory_kind_district", "kind", "district"),)
    kind: Mapped[e.DirectoryKind] = enum_col(e.DirectoryKind)
    name: Mapped[str] = mapped_column(String(200))
    office: Mapped[str | None] = mapped_column(String(160))
    district: Mapped[str | None] = mapped_column(String(80))  # where the office is
    taluka: Mapped[str | None] = mapped_column(String(80))
    address: Mapped[str | None] = mapped_column(Text)
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    districts_served: Mapped[list[Any]] = mapped_column(JSONB, default=list)  # ["ALL"] for the whole province
    needs: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    about: Mapped[str] = mapped_column(Text, default="")
    who_for: Mapped[str | None] = mapped_column(String(300))
    conditions: Mapped[str | None] = mapped_column(Text)
    phones: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    email: Mapped[str | None] = mapped_column(String(200))
    website: Mapped[str | None] = mapped_column(String(300))
    hours: Mapped[str | None] = mapped_column(String(160))
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)  # jobs: pay, skills, last day
    source_url: Mapped[str | None] = mapped_column(String(400))
    source_name: Mapped[str | None] = mapped_column(String(200))
    checked_on: Mapped[date | None] = mapped_column(Date)
    caution: Mapped[str | None] = mapped_column(Text)
    status: Mapped[e.DirectoryStatus] = enum_col(e.DirectoryStatus, default=e.DirectoryStatus.LISTED)
    is_public: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    seed_key: Mapped[str | None] = mapped_column(String(80), unique=True)
    added_by_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    visitor_key: Mapped[str | None] = mapped_column(String(64), index=True)  # which browser on the public link entered this (a one-way fingerprint)
    copy_of: Mapped[uuid.UUID | None] = fk("directory_entries.id", nullable=True, ondelete="CASCADE")  # a visitor's own changed copy of a shared entry
    contacts: Mapped[list[DirectoryContact]] = relationship(back_populates="entry", cascade="all, delete-orphan", order_by="DirectoryContact.at.desc()")


class DirectoryContact(PK, Base):
    """What a person on the team did to reach an organisation. The software never writes or calls by itself."""
    __tablename__ = "directory_contacts"
    entry_id: Mapped[uuid.UUID] = fk("directory_entries.id", ondelete="CASCADE")
    at: Mapped[datetime] = mapped_column(TS, server_default=func.clock_timestamp())
    channel: Mapped[e.ContactChannel] = enum_col(e.ContactChannel)
    spoke_to: Mapped[str | None] = mapped_column(EncryptedText)
    outcome: Mapped[str] = mapped_column(EncryptedText)
    next_on: Mapped[date | None] = mapped_column(Date)
    by_id: Mapped[uuid.UUID] = fk("users.id")
    visitor_key: Mapped[str | None] = mapped_column(String(64), index=True)  # which browser on the public link entered this (a one-way fingerprint)
    by: Mapped[User] = relationship(lazy="joined")
    entry: Mapped[DirectoryEntry] = relationship(back_populates="contacts")


class CaseRecord(PK, Stamps, Base):
    """An employer's record or an earlier interview, typed in by staff so it can be laid beside the other sources."""
    __tablename__ = "case_records"
    case_id: Mapped[uuid.UUID] = fk("cases.id", ondelete="CASCADE")
    kind: Mapped[e.RecordKind] = enum_col(e.RecordKind)
    title: Mapped[str] = mapped_column(EncryptedText)
    recorded_on: Mapped[date | None] = mapped_column(Date)
    taken_by: Mapped[str | None] = mapped_column(EncryptedText)
    text: Mapped[str] = mapped_column(EncryptedText)
    figures: Mapped[dict[str, Any]] = mapped_column(EncryptedJSON, default=dict)  # topic -> value
    evidence_id: Mapped[uuid.UUID | None] = fk("evidence_documents.id", nullable=True)
    added_by_id: Mapped[uuid.UUID] = fk("users.id")


class CaseFollowUp(PK, Stamps, Base):
    __tablename__ = "case_followups"
    __table_args__ = (UniqueConstraint("case_id", "auto_key"), Index("ix_case_followups_status_due", "status", "due_on"))
    case_id: Mapped[uuid.UUID] = fk("cases.id", ondelete="CASCADE")
    kind: Mapped[e.FollowUpKind] = enum_col(e.FollowUpKind)
    title: Mapped[str] = mapped_column(String(250))
    due_on: Mapped[date] = mapped_column(Date)
    status: Mapped[e.FollowUpStatus] = enum_col(e.FollowUpStatus, default=e.FollowUpStatus.OPEN)
    assigned_to_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    entry_id: Mapped[uuid.UUID | None] = fk("directory_entries.id", nullable=True)
    task_id: Mapped[uuid.UUID | None] = fk("rehabilitation_tasks.id", nullable=True, ondelete="SET NULL")
    outcome: Mapped[str | None] = mapped_column(EncryptedText)
    done_at: Mapped[datetime | None] = mapped_column(TS)
    done_by_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    created_by_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)  # empty = planned by the software
    auto_key: Mapped[str | None] = mapped_column(String(60))
    assigned_to: Mapped[User | None] = relationship(foreign_keys=[assigned_to_id], lazy="joined")
    done_by: Mapped[User | None] = relationship(foreign_keys=[done_by_id], lazy="joined")
    entry: Mapped[DirectoryEntry | None] = relationship(lazy="joined")
    case: Mapped[Case] = relationship(lazy="joined")


# --------------------------------------------------------------------------- agents, consent, audit


class WorkflowRun(PK, Stamps, Base):
    __tablename__ = "workflow_runs"
    case_id: Mapped[uuid.UUID] = fk("cases.id", ondelete="CASCADE")
    status: Mapped[e.RunStatus] = enum_col(e.RunStatus, default=e.RunStatus.RUNNING)
    current_step: Mapped[str | None] = mapped_column(String(60))
    failed_steps: Mapped[list[Any]] = mapped_column(JSONB, default=list)
    triggered_by: Mapped[str] = mapped_column(String(160))
    finished_at: Mapped[datetime | None] = mapped_column(TS)


class AgentExecution(PK, Base):
    __tablename__ = "agent_executions"
    case_id: Mapped[uuid.UUID | None] = fk("cases.id", ondelete="CASCADE", nullable=True)
    workflow_run_id: Mapped[uuid.UUID | None] = fk("workflow_runs.id", ondelete="CASCADE", nullable=True)
    agent_code: Mapped[str] = mapped_column(String(40), index=True)
    agent_name: Mapped[str] = mapped_column(String(80))
    mode: Mapped[str] = mapped_column(String(30))
    attempt: Mapped[int] = mapped_column(Integer, default=1)
    status: Mapped[e.ExecStatus] = enum_col(e.ExecStatus)
    started_at: Mapped[datetime] = mapped_column(TS, server_default=func.clock_timestamp(), index=True)
    duration_ms: Mapped[int | None] = mapped_column(Integer)
    output: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    error: Mapped[str | None] = mapped_column(Text)


class AgentMessage(PK, Base):
    __tablename__ = "agent_messages"
    execution_id: Mapped[uuid.UUID] = fk("agent_executions.id", ondelete="CASCADE")
    case_id: Mapped[uuid.UUID | None] = fk("cases.id", ondelete="CASCADE", nullable=True)
    from_agent: Mapped[str] = mapped_column(String(40))
    to_agent: Mapped[str] = mapped_column(String(40))
    content: Mapped[str] = mapped_column(EncryptedText)
    at: Mapped[datetime] = mapped_column(TS, server_default=func.clock_timestamp())


class ConsentRecord(PK, Base):
    __tablename__ = "consent_records"
    worker_id: Mapped[uuid.UUID] = fk("workers.id", ondelete="CASCADE")
    case_id: Mapped[uuid.UUID] = fk("cases.id", ondelete="CASCADE")
    scope: Mapped[e.ConsentScope] = enum_col(e.ConsentScope)
    granted: Mapped[bool] = mapped_column(Boolean)
    purpose: Mapped[str] = mapped_column(Text)
    method: Mapped[str] = mapped_column(String(60))  # WORKER_PORTAL | IN_PERSON | PHONE
    language: Mapped[e.Language] = enum_col(e.Language)
    recorded_by_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(TS, server_default=func.clock_timestamp())
    withdrawn_at: Mapped[datetime | None] = mapped_column(TS)


class AuditLog(Base):
    """Append-only (a database trigger blocks UPDATE and DELETE) and hash-chained so tampering is detectable."""
    __tablename__ = "audit_logs"
    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    at: Mapped[datetime] = mapped_column(TS, nullable=False, index=True)
    actor_kind: Mapped[e.ActorKind] = enum_col(e.ActorKind)
    actor_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    actor_label: Mapped[str] = mapped_column(String(160))
    action: Mapped[str] = mapped_column(String(80), index=True)
    entity_type: Mapped[str | None] = mapped_column(String(60))
    entity_id: Mapped[str | None] = mapped_column(String(60))
    case_id: Mapped[uuid.UUID | None] = mapped_column(UUID(as_uuid=True), index=True)
    visitor_key: Mapped[str | None] = mapped_column(String(64), index=True)
    details: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    prev_hash: Mapped[str] = mapped_column(String(64))
    entry_hash: Mapped[str] = mapped_column(String(64))


class Translation(PK, Base):
    """English for words written or spoken in another language. Found again by a keyed fingerprint, so the original is not stored here."""
    __tablename__ = "translations"
    digest: Mapped[str] = mapped_column(String(64), unique=True)
    language: Mapped[str] = mapped_column(String(2))
    english: Mapped[str] = mapped_column(EncryptedText)
    numbers_match: Mapped[bool] = mapped_column(Boolean)
    created_at: Mapped[datetime] = mapped_column(TS, server_default=func.now(), nullable=False)


class SystemSetting(Base):
    __tablename__ = "system_settings"
    key: Mapped[str] = mapped_column(String(80), primary_key=True)
    value: Mapped[dict[str, Any]] = mapped_column(JSONB)
    description: Mapped[str] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(TS, server_default=func.now(), onupdate=func.now())
    updated_by_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)


# --------------------------------------------------------------------------- safety of threatened families, and protection against attacks


class SafetyAlert(PK, Stamps, Base):
    """A family says it is being threatened. It may come without a case. The software contacts nobody: people answer it."""
    __tablename__ = "safety_alerts"
    __table_args__ = (Index("ix_safety_alerts_open", "status", "respond_by"), CheckConstraint("status IN ('NEW','SEEN','ACTING','CLOSED')", name="status_valid"), CheckConstraint("status <> 'CLOSED' OR closed_by_id IS NOT NULL", name="closed_by_person"))
    reference: Mapped[str] = mapped_column(String(24), unique=True)
    case_id: Mapped[uuid.UUID | None] = fk("cases.id", nullable=True, ondelete="CASCADE")
    origin: Mapped[str] = mapped_column(String(30), default="BUTTON")  # BUTTON | MISSED_CHECK_IN | STAFF
    status: Mapped[str] = mapped_column(String(20), default="NEW")
    danger_now: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    language: Mapped[e.Language] = enum_col(e.Language)
    district: Mapped[str | None] = mapped_column(String(80))
    threats: Mapped[list[Any]] = mapped_column(EncryptedJSON, default=list)
    words: Mapped[str | None] = mapped_column(EncryptedText)
    who: Mapped[str | None] = mapped_column(EncryptedText)
    place: Mapped[str | None] = mapped_column(EncryptedText)
    phone: Mapped[str | None] = mapped_column(EncryptedText)
    safe_contact: Mapped[str] = mapped_column(String(40), default="DO_NOT_CONTACT", server_default="DO_NOT_CONTACT")
    safe_time: Mapped[str | None] = mapped_column(EncryptedText)
    position: Mapped[dict[str, Any] | None] = mapped_column(EncryptedJSON)  # where the phone is, only if the person said yes: lat, lng, metres, at
    voice_key: Mapped[str | None] = mapped_column(String(80))
    voice_mime: Mapped[str | None] = mapped_column(String(80))
    token_hash: Mapped[str | None] = mapped_column(String(64), index=True)  # lets the page that sent the alert add the recording and a newer position
    respond_by: Mapped[datetime] = mapped_column(TS)
    overdue_told: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    seen_at: Mapped[datetime | None] = mapped_column(TS)
    seen_by_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(TS)
    closed_by_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, default=False, server_default=text("false"))
    visitor_key: Mapped[str | None] = mapped_column(String(64), index=True)  # which browser on the public link entered this (a one-way fingerprint)
    case: Mapped[Case | None] = relationship(lazy="joined")
    seen_by: Mapped[User | None] = relationship(foreign_keys=[seen_by_id], lazy="joined")
    steps: Mapped[list[SafetyStep]] = relationship(back_populates="alert", cascade="all, delete-orphan", order_by="SafetyStep.at")


class SafetyStep(PK, Base):
    """What a person did about an alert. Never changed afterwards."""
    __tablename__ = "safety_steps"
    alert_id: Mapped[uuid.UUID] = fk("safety_alerts.id", ondelete="CASCADE")
    at: Mapped[datetime] = mapped_column(TS, server_default=func.clock_timestamp())
    code: Mapped[str] = mapped_column(String(40))
    note: Mapped[str | None] = mapped_column(EncryptedText)
    by_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    by: Mapped[User | None] = relationship(lazy="joined")
    alert: Mapped[SafetyAlert] = relationship(back_populates="steps")


class SafetyCheckIn(PK, Stamps, Base):
    """The family presses "I am safe" before a time they choose. If they do not, the team is told."""
    __tablename__ = "safety_check_ins"
    case_id: Mapped[uuid.UUID] = mapped_column(UUID(as_uuid=True), ForeignKey("cases.id", ondelete="CASCADE"), unique=True)
    every_hours: Mapped[int] = mapped_column(Integer)
    next_due: Mapped[datetime] = mapped_column(TS, index=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))
    last_ok_at: Mapped[datetime | None] = mapped_column(TS)
    case: Mapped[Case] = relationship(lazy="joined")


class VigilanceCommittee(PK, Stamps, Base):
    """What a person found out about the District Vigilance Committee of one district. Nothing is assumed: a district without a row is "not checked yet"."""
    __tablename__ = "vigilance_committees"
    __table_args__ = (CheckConstraint("standing IN ('UNKNOWN','ACTIVE','NOT_ACTIVE')", name="standing_valid"),)
    district: Mapped[str] = mapped_column(String(80), index=True)
    standing: Mapped[str] = mapped_column(String(20), default="UNKNOWN")
    complaint_cell: Mapped[str] = mapped_column(String(10), default="UNKNOWN")  # YES | NO | UNKNOWN
    ngo_seat: Mapped[str] = mapped_column(String(10), default="UNKNOWN")
    contact: Mapped[str | None] = mapped_column(EncryptedText)
    next_meeting: Mapped[date | None] = mapped_column(Date)
    note: Mapped[str | None] = mapped_column(EncryptedText)
    checked_on: Mapped[date | None] = mapped_column(Date)
    checked_by_id: Mapped[uuid.UUID | None] = fk("users.id", nullable=True)
    visitor_key: Mapped[str | None] = mapped_column(String(64), index=True)
    checked_by: Mapped[User | None] = relationship(lazy="joined")


class GovernmentLetter(PK, Stamps, Base):
    """A person sent a case to a government office. The software sends nothing: it remembers the date, the number and the reply."""
    __tablename__ = "government_letters"
    __table_args__ = (Index("ix_government_letters_open", "status", "remind_on"), CheckConstraint("worker_agreed", name="only_if_the_worker_agreed"), CheckConstraint("status <> 'REPLIED' OR replied_on IS NOT NULL", name="reply_has_a_date"))
    case_id: Mapped[uuid.UUID] = fk("cases.id", ondelete="CASCADE")
    office: Mapped[str] = mapped_column(String(40))
    office_name: Mapped[str] = mapped_column(String(200))
    district: Mapped[str | None] = mapped_column(String(80))
    sent_on: Mapped[date] = mapped_column(Date)
    number: Mapped[str | None] = mapped_column(String(120))
    worker_agreed: Mapped[bool] = mapped_column(Boolean)
    remind_on: Mapped[date] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(20), default="WAITING")  # WAITING | REPLIED | CLOSED
    replied_on: Mapped[date | None] = mapped_column(Date)
    reply: Mapped[str | None] = mapped_column(EncryptedText)
    note: Mapped[str | None] = mapped_column(EncryptedText)
    sent_by_id: Mapped[uuid.UUID] = fk("users.id")
    case: Mapped[Case] = relationship(lazy="joined")
    sent_by: Mapped[User] = relationship(lazy="joined")


class SecurityEvent(Base):
    """Signs of an attack. The address is kept only as a keyed fingerprint."""
    __tablename__ = "security_events"
    id: Mapped[int] = mapped_column(BigInteger, Identity(always=True), primary_key=True)
    at: Mapped[datetime] = mapped_column(TS, server_default=func.clock_timestamp(), index=True)
    kind: Mapped[str] = mapped_column(String(40))
    source: Mapped[str] = mapped_column(String(64), index=True)
    points: Mapped[int] = mapped_column(Integer, default=1)


class BlockedSource(Base):
    __tablename__ = "blocked_sources"
    source: Mapped[str] = mapped_column(String(64), primary_key=True)
    until: Mapped[datetime] = mapped_column(TS, index=True)
    since: Mapped[datetime] = mapped_column(TS, server_default=func.now())


class RateHit(Base):
    """Counts shared by every copy of the program, so that an attacker cannot start again on another copy."""
    __tablename__ = "rate_hits"
    key: Mapped[str] = mapped_column(String(160), primary_key=True)
    window: Mapped[int] = mapped_column(BigInteger, primary_key=True)
    hits: Mapped[int] = mapped_column(Integer, default=0)


# Every enum column gets a database CHECK, so invalid statuses cannot be written even by direct SQL.
for _table in Base.metadata.tables.values():
    for _col in _table.columns:
        if isinstance(_col.type, Enum):
            _allowed = ",".join(f"'{v}'" for v in _col.type.enums)
            _table.append_constraint(CheckConstraint(f"{_col.name} IN ({_allowed})", name=f"{_col.name}_valid"))
