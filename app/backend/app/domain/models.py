"""Relational mappings for the grant application and consultation workflows."""

from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from ..core import Base


def now():
    return datetime.now(timezone.utc).replace(tzinfo=None)


class Project(Base):
    __tablename__ = "grant_projects"
    id = Column(Integer, primary_key=True)
    code = Column(String(64), nullable=False, unique=True)
    name = Column(String(255), nullable=False)
    level = Column(String(60), nullable=False)
    source = Column(String(160), nullable=False)
    discipline = Column(String(120), nullable=False)
    deadline = Column(DateTime, nullable=False)
    funding = Column(Integer, nullable=False, default=0)
    description = Column(Text, nullable=False)
    requirements = Column(Text, nullable=False)
    status = Column(String(40), nullable=False, default="PUBLISHED")
    createdAt = Column(DateTime, nullable=False, default=now)


class Recommendation(Base):
    __tablename__ = "recommendations"
    __table_args__ = (UniqueConstraint("userId", "projectId"),)
    id = Column(Integer, primary_key=True)
    userId = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    projectId = Column(Integer, ForeignKey("grant_projects.id"), index=True, nullable=False)
    matchScore = Column(Numeric(5, 1), nullable=False)
    reason = Column(Text, nullable=False)
    feedback = Column(String(40), nullable=False, default="NONE")
    collected = Column(Boolean, nullable=False, default=False)
    applied = Column(Boolean, nullable=False, default=False)
    createdAt = Column(DateTime, nullable=False, default=now)
    subscribed = Column(Boolean, nullable=False, default=False)


class Task(Base):
    __tablename__ = "tasks"
    id = Column(Integer, primary_key=True)
    userId = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    title = Column(String(255), nullable=False)
    type = Column(String(80), nullable=False)
    priority = Column(String(40), nullable=False, default="MEDIUM")
    deadline = Column(DateTime)
    status = Column(String(40), nullable=False, default="PENDING")
    relatedUrl = Column(String(255))
    systemGenerated = Column(Boolean, nullable=False, default=False)
    createdAt = Column(DateTime, nullable=False, default=now)
    deletedAt = Column(DateTime)


class Achievement(Base):
    __tablename__ = "achievements"
    id = Column(Integer, primary_key=True)
    userId = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    title = Column(String(255), nullable=False)
    type = Column(String(60), nullable=False)
    year = Column(Integer, nullable=False)
    doi = Column(String(180))
    description = Column(Text)
    status = Column(String(40), nullable=False, default="ACTIVE")
    referenceCount = Column(Integer, nullable=False, default=0)
    createdAt = Column(DateTime, nullable=False, default=now)


class Asset(Base):
    __tablename__ = "data_assets"
    id = Column(Integer, primary_key=True)
    ownerId = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    title = Column(String(255), nullable=False)
    type = Column(String(60), nullable=False)
    tags = Column(String(255))
    content = Column(Text, nullable=False)
    authorizedConsultantId = Column(Integer, ForeignKey("users.id"), index=True)
    referenceCount = Column(Integer, nullable=False, default=0)
    status = Column(String(40), nullable=False, default="ACTIVE")
    createdAt = Column(DateTime, nullable=False, default=now)


class Requirement(Base):
    __tablename__ = "requirements"
    id = Column(Integer, primary_key=True)
    researcherId = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    consultantId = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    projectId = Column(Integer, ForeignKey("grant_projects.id"), index=True)
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=False)
    budget = Column(Integer, nullable=False)
    status = Column(String(40), nullable=False, default="OPEN")
    createdAt = Column(DateTime, nullable=False, default=now)


class Order(Base):
    __tablename__ = "orders"
    id = Column(Integer, primary_key=True)
    orderNo = Column(String(64), nullable=False, unique=True)
    requirementId = Column(Integer, ForeignKey("requirements.id"), index=True)
    researcherId = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    consultantId = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    serviceType = Column(String(80), nullable=False)
    amount = Column(Numeric(12, 2), nullable=False)
    status = Column(String(40), nullable=False, default="PENDING_PAYMENT")
    deliverable = Column(Text)
    rating = Column(Integer)
    review = Column(Text)
    paidAt = Column(DateTime)
    deliveredAt = Column(DateTime)
    acceptedAt = Column(DateTime)
    createdAt = Column(DateTime, nullable=False, default=now)


class Service(Base):
    __tablename__ = "service_projects"
    id = Column(Integer, primary_key=True)
    orderId = Column(Integer, ForeignKey("orders.id"), index=True, nullable=False, unique=True)
    projectName = Column(String(255), nullable=False)
    researcherId = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    consultantId = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    status = Column(String(40), nullable=False, default="PENDING_ACCEPT")
    progress = Column(Integer, nullable=False, default=0)
    deadline = Column(DateTime, nullable=False)
    deliverable = Column(Text)
    createdAt = Column(DateTime, nullable=False, default=now)
    updatedAt = Column(DateTime, nullable=False, default=now, onupdate=now)


class Activity(Base):
    __tablename__ = "service_activities"
    id = Column(Integer, primary_key=True)
    projectId = Column(Integer, ForeignKey("service_projects.id"), index=True, nullable=False)
    actorId = Column(Integer, ForeignKey("users.id"), index=True)
    kind = Column(String(48), nullable=False)
    title = Column(String(255), nullable=False)
    content = Column(Text, nullable=False)
    status = Column(String(40), nullable=False, default="INFO")
    createdAt = Column(DateTime, nullable=False, default=now)
    resolvedAt = Column(DateTime)


class Conversation(Base):
    __tablename__ = "conversations"
    __table_args__ = (UniqueConstraint("researcherId", "consultantId"),)
    id = Column(Integer, primary_key=True)
    researcherId = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    consultantId = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    orderId = Column(Integer, ForeignKey("orders.id"), index=True)
    source = Column(String(80), nullable=False, default="DIRECT")
    lastMessageAt = Column(DateTime, nullable=False, default=now)
    createdAt = Column(DateTime, nullable=False, default=now)


class Message(Base):
    __tablename__ = "messages"
    attachmentKey = Column(String(600))
    id = Column(Integer, primary_key=True)
    conversationId = Column(Integer, ForeignKey("conversations.id"), index=True, nullable=False)
    senderId = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    content = Column(Text, nullable=False)
    type = Column(String(40), nullable=False, default="TEXT")
    status = Column(String(40), nullable=False, default="SENT")
    createdAt = Column(DateTime, nullable=False, default=now)


class File(Base):
    __tablename__ = "files"
    id = Column(Integer, primary_key=True)
    fileKey = Column(String(600), nullable=False, unique=True)
    ownerId = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    conversationId = Column(Integer, ForeignKey("conversations.id"), index=True)
    name = Column(String(255), nullable=False)
    size = Column(Integer, nullable=False)
    contentType = Column(String(120))
    createdAt = Column(DateTime, nullable=False, default=now)
    sessionId = Column(Integer, ForeignKey("qa_sessions.id"), index=True)
    data = Column(LargeBinary, nullable=False)


class QuestionSession(Base):
    __tablename__ = "qa_sessions"
    id = Column(Integer, primary_key=True)
    userId = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    title = Column(String(255), nullable=False)
    archived = Column(Boolean, nullable=False, default=False)
    createdAt = Column(DateTime, nullable=False, default=now)


class Answer(Base):
    __tablename__ = "qa_messages"
    id = Column(Integer, primary_key=True)
    sessionId = Column(Integer, ForeignKey("qa_sessions.id"), index=True, nullable=False)
    senderRole = Column(String(40), nullable=False)
    content = Column(Text, nullable=False)
    citations = Column(Text)
    attachmentKey = Column(String(600))
    attachmentName = Column(String(255))
    attachmentSize = Column(Integer)
    feedback = Column(String(20))
    createdAt = Column(DateTime, nullable=False, default=now)


class Draft(Base):
    __tablename__ = "drafts"
    __table_args__ = (UniqueConstraint("userId", "projectId"),)
    id = Column(Integer, primary_key=True)
    userId = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    projectId = Column(Integer, ForeignKey("grant_projects.id"), index=True, nullable=False)
    title = Column(String(255), nullable=False)
    content = Column(Text, nullable=False)
    step = Column(Integer, nullable=False, default=1)
    status = Column(String(40), nullable=False, default="EDITING")
    preReview = Column(Text)
    polishedContent = Column(Text)
    comments = Column(Text)
    updatedAt = Column(DateTime, nullable=False, default=now, onupdate=now)


class Notice(Base):
    __tablename__ = "notifications"
    id = Column(Integer, primary_key=True)
    userId = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    title = Column(String(255), nullable=False)
    content = Column(Text, nullable=False)
    type = Column(String(60), nullable=False, default="SYSTEM")
    isRead = Column(Boolean, nullable=False, default=False)
    relatedUrl = Column(String(255))
    createdAt = Column(DateTime, nullable=False, default=now)


class Announcement(Base):
    __tablename__ = "announcements"
    id = Column(Integer, primary_key=True)
    title = Column(String(255), nullable=False)
    content = Column(Text, nullable=False)
    status = Column(String(40), nullable=False, default="PUBLISHED")
    publishedAt = Column(DateTime, nullable=False, default=now)


class Policy(Base):
    __tablename__ = "policies"
    id = Column(Integer, primary_key=True)
    title = Column(String(255), nullable=False)
    category = Column(String(80), nullable=False)
    summary = Column(Text, nullable=False)
    content = Column(Text, nullable=False)
    source = Column(String(160), nullable=False)
    tags = Column(String(255))
    expired = Column(Boolean, nullable=False, default=False)
    publishedAt = Column(DateTime, nullable=False, default=now)


class Favorite(Base):
    __tablename__ = "policy_favorites"
    __table_args__ = (UniqueConstraint("userId", "policyId"),)
    id = Column(Integer, primary_key=True)
    userId = Column(Integer, ForeignKey("users.id"), index=True, nullable=False)
    policyId = Column(Integer, ForeignKey("policies.id"), index=True, nullable=False)
    createdAt = Column(DateTime, nullable=False, default=now)


class Config(Base):
    __tablename__ = "configs"
    id = Column(Integer, primary_key=True)
    configKey = Column(String(100), nullable=False, unique=True)
    configValue = Column(Text, nullable=False)
    description = Column(String(255), nullable=False)
    updatedAt = Column(DateTime, nullable=False, default=now, onupdate=now)


class Alert(Base):
    __tablename__ = "alerts"
    id = Column(Integer, primary_key=True)
    level = Column(String(40), nullable=False)
    title = Column(String(255), nullable=False)
    source = Column(String(100), nullable=False)
    status = Column(String(40), nullable=False, default="PENDING")
    createdAt = Column(DateTime, nullable=False, default=now)


class Audit(Base):
    __tablename__ = "audit_logs"
    id = Column(Integer, primary_key=True)
    eventId = Column(String(80), nullable=False, unique=True)
    eventType = Column(String(100), nullable=False)
    actorId = Column(Integer, ForeignKey("users.id"), index=True)
    action = Column(String(160), nullable=False)
    resource = Column(String(100), nullable=False)
    resourceId = Column(String(80))
    traceId = Column(String(80), nullable=False)
    beforeValue = Column(Text)
    afterValue = Column(Text)
    createdAt = Column(DateTime, nullable=False, default=now)
