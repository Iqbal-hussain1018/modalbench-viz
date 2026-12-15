"""
SQLite database layer for ModalBench Viz using SQLAlchemy.

Author: Iqbal Hussain Syed
Copyright (c) 2026 Iqbal Hussain Syed
MSc Computer Science (COMP702), University of Liverpool
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

from sqlalchemy import (
    Boolean,
    Column,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
    event,
    select,
    func,
    delete,
)
from sqlalchemy.orm import (
    DeclarativeBase,
    Session,
    relationship,
    sessionmaker,
)


class Base(DeclarativeBase):
    pass


class Logic(Base):
    __tablename__ = "logics"

    id = Column(Integer, primary_key=True)
    name = Column(String(32), unique=True, nullable=False, index=True)

    measurements = relationship("Measurement", back_populates="logic")


class Prover(Base):
    __tablename__ = "provers"

    id = Column(Integer, primary_key=True)
    name = Column(String(64), unique=True, nullable=False, index=True)

    configurations = relationship("Configuration", back_populates="prover")
    measurements = relationship("Measurement", back_populates="prover")


class Configuration(Base):
    __tablename__ = "configurations"
    __table_args__ = (UniqueConstraint("prover_id", "name", name="uq_prover_config"),)

    id = Column(Integer, primary_key=True)
    prover_id = Column(Integer, ForeignKey("provers.id"), nullable=False)
    name = Column(String(256), nullable=False)

    prover = relationship("Prover", back_populates="configurations")
    measurements = relationship("Measurement", back_populates="configuration")


class BenchmarkFamily(Base):
    __tablename__ = "benchmark_families"

    id = Column(Integer, primary_key=True)
    name = Column(String(64), unique=True, nullable=False, index=True)
    short_name = Column(String(64), nullable=False, index=True)

    formulae = relationship("Formula", back_populates="family")


class Formula(Base):
    __tablename__ = "formulae"
    __table_args__ = (UniqueConstraint("family_id", "formula_id", name="uq_family_formula"),)

    id = Column(Integer, primary_key=True)
    family_id = Column(Integer, ForeignKey("benchmark_families.id"), nullable=False)
    formula_id = Column(String(16), nullable=False)
    formula_key = Column(String(64), nullable=False, index=True)
    formula_path = Column(Text, nullable=True)

    family = relationship("BenchmarkFamily", back_populates="formulae")
    measurements = relationship("Measurement", back_populates="formula")


class SourceFile(Base):
    __tablename__ = "source_files"

    id = Column(Integer, primary_key=True)
    filename = Column(String(512), unique=True, nullable=False)
    axiom_config = Column(String(256), nullable=True)
    reduction = Column(String(256), nullable=True)
    machine = Column(String(64), nullable=True)
    sat_status = Column(String(16), nullable=True)

    measurements = relationship("Measurement", back_populates="source_file")


class Measurement(Base):
    __tablename__ = "measurements"
    __table_args__ = (
        UniqueConstraint(
            "formula_id",
            "prover_id",
            "configuration_id",
            "logic_id",
            "source_file_id",
            name="uq_measurement",
        ),
    )

    id = Column(Integer, primary_key=True)
    formula_id = Column(Integer, ForeignKey("formulae.id"), nullable=False, index=True)
    prover_id = Column(Integer, ForeignKey("provers.id"), nullable=False, index=True)
    configuration_id = Column(Integer, ForeignKey("configurations.id"), nullable=False)
    logic_id = Column(Integer, ForeignKey("logics.id"), nullable=False, index=True)
    source_file_id = Column(Integer, ForeignKey("source_files.id"), nullable=False)

    execution_time = Column(Float, nullable=True)  # None if timeout
    is_timeout = Column(Boolean, nullable=False, default=False)
    sat_status = Column(String(16), nullable=True)  # Sat / Unsat / Unknown

    formula = relationship("Formula", back_populates="measurements")
    prover = relationship("Prover", back_populates="measurements")
    configuration = relationship("Configuration", back_populates="measurements")
    logic = relationship("Logic", back_populates="measurements")
    source_file = relationship("SourceFile", back_populates="measurements")


def default_db_path() -> Path:
    """Default SQLite path relative to the package root (modalbench_viz/)."""
    root = Path(__file__).resolve().parent.parent
    db_dir = root / "db"
    db_dir.mkdir(parents=True, exist_ok=True)
    return db_dir / "modalbench.db"


def get_engine(db_path: Optional[str | Path] = None):
    path = Path(db_path) if db_path else default_db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    url = f"sqlite:///{path.as_posix()}"
    engine = create_engine(url, echo=False, future=True)

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_conn, _connection_record):
        cursor = dbapi_conn.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.close()

    return engine


def init_db(db_path: Optional[str | Path] = None):
    engine = get_engine(db_path)
    Base.metadata.create_all(engine)
    return engine


def get_session_factory(db_path: Optional[str | Path] = None) -> sessionmaker:
    engine = init_db(db_path)
    return sessionmaker(bind=engine, expire_on_commit=False, future=True)


def get_or_create(session: Session, model, defaults: Optional[dict] = None, **kwargs):
    """Classic get-or-create helper."""
    instance = session.execute(select(model).filter_by(**kwargs)).scalar_one_or_none()
    if instance:
        return instance, False
    params = {**kwargs, **(defaults or {})}
    instance = model(**params)
    session.add(instance)
    session.flush()
    return instance, True


def clear_all_data(session: Session) -> None:
    """Remove all measurements and dimension rows (keeps schema)."""
    session.execute(delete(Measurement))
    session.execute(delete(Formula))
    session.execute(delete(BenchmarkFamily))
    session.execute(delete(SourceFile))
    session.execute(delete(Configuration))
    session.execute(delete(Prover))
    session.execute(delete(Logic))
    session.commit()


def count_measurements(session: Session) -> int:
    return session.execute(select(func.count(Measurement.id))).scalar_one()
