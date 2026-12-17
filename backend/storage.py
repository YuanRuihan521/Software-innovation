from sqlalchemy import JSON, Integer, String, UniqueConstraint
from sqlalchemy.orm import DeclarativeBase, mapped_column


class Base(DeclarativeBase):
    pass


class Task(Base):
    __tablename__ = "tasks"
    id = mapped_column(String(32), primary_key=True)
    owner = mapped_column(String(64), index=True, nullable=False)
    meta = mapped_column(JSON, nullable=False)
    version = mapped_column(Integer, nullable=False)
    snapshot = mapped_column(JSON, nullable=False)


class Proposal(Base):
    __tablename__ = "proposals"
    id = mapped_column(String(32), primary_key=True)
    owner = mapped_column(String(64), index=True, nullable=False)
    task = mapped_column(String(32), index=True, nullable=False)
    base = mapped_column(Integer, nullable=False)
    source = mapped_column(String(64), nullable=False)
    body = mapped_column(JSON, nullable=False)
    state = mapped_column(String(16), default="pending")


class Revision(Base):
    __tablename__ = "revisions"
    __table_args__ = (
        UniqueConstraint("task", "version"),
        UniqueConstraint("owner", "request"),
        UniqueConstraint("owner", "source", "task"),
    )
    id = mapped_column(String(32), primary_key=True)
    owner = mapped_column(String(64), nullable=False)
    request = mapped_column(String(64), nullable=False)
    task = mapped_column(String(32), nullable=False)
    version = mapped_column(Integer, nullable=False)
    source = mapped_column(String(64), nullable=False)
    body = mapped_column(JSON, nullable=False)


class Source(Base):
    __tablename__ = "sources"
    id = mapped_column(String(32), primary_key=True)
    owner = mapped_column(String(64), index=True, nullable=False)
    task = mapped_column(String(32), index=True, nullable=False)
    version = mapped_column(Integer, nullable=False)
    fingerprint = mapped_column(String(64), index=True, nullable=False)
    kind = mapped_column(String(24), nullable=False)
    page = mapped_column(Integer)
    published = mapped_column(String(40))


class Clause(Base):
    __tablename__ = "clauses"
    id = mapped_column(String(32), primary_key=True)
    owner = mapped_column(String(64), index=True, nullable=False)
    task = mapped_column(String(32), index=True, nullable=False)
    version = mapped_column(Integer, nullable=False)
    source = mapped_column(String(64), index=True, nullable=False)
    field = mapped_column(String(40), nullable=False)
    action = mapped_column(String(16), nullable=False)
    value = mapped_column(JSON)
    proof = mapped_column(JSON, nullable=False)


class SavedPlan(Base):
    __tablename__ = "plans"
    id = mapped_column(String(32), primary_key=True)
    owner = mapped_column(String(64), index=True, nullable=False)
    task = mapped_column(String(32), index=True, nullable=False)
    version = mapped_column(Integer, nullable=False)
    body = mapped_column(JSON, nullable=False)
