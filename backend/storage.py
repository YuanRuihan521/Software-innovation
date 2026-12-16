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
