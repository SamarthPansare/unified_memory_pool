from __future__ import annotations

import json
from contextlib import contextmanager
from typing import Any, Generator

from sqlalchemy import DateTime, String, Text, create_engine, event, select
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker

from ump.core.models import Decision, Project, UserPreference


class Base(DeclarativeBase):
    pass


class DBProject(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    name: Mapped[str] = mapped_column(String, nullable=False)
    path: Mapped[str] = mapped_column(String, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    languages: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    frameworks: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    conventions: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[Any] = mapped_column(DateTime(timezone=True), nullable=False)


class DBDecision(Base):
    __tablename__ = "decisions"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    project_id: Mapped[str] = mapped_column(String, nullable=False, index=True)
    title: Mapped[str] = mapped_column(String, nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    alternatives_considered: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    decided_at: Mapped[Any] = mapped_column(DateTime(timezone=True), nullable=False)


class DBUserPreference(Base):
    __tablename__ = "user_preferences"

    id: Mapped[str] = mapped_column(String, primary_key=True)
    key: Mapped[str] = mapped_column(String, nullable=False, index=True)
    value: Mapped[str] = mapped_column(Text, nullable=False)
    scope: Mapped[str] = mapped_column(String, nullable=False)
    project_id: Mapped[str | None] = mapped_column(String, nullable=True, index=True)


class StructuredStore:
    def __init__(self, db_path: str) -> None:
        self._engine = create_engine(f"sqlite:///{db_path}", echo=False)

        @event.listens_for(self._engine, "connect")
        def _set_wal_mode(dbapi_conn, _connection_record):
            dbapi_conn.execute("PRAGMA journal_mode=WAL")

        Base.metadata.create_all(self._engine)
        self._Session = sessionmaker(bind=self._engine, expire_on_commit=False)

    @contextmanager
    def _session(self) -> Generator[Session, None, None]:
        session: Session = self._Session()
        try:
            yield session
            session.commit()
        except Exception:
            session.rollback()
            raise
        finally:
            session.close()

    # --- Conversion helpers ---

    def _to_pydantic_project(self, db: DBProject) -> Project:
        return Project(
            id=db.id,
            name=db.name,
            path=db.path,
            description=db.description,
            languages=json.loads(db.languages),
            frameworks=json.loads(db.frameworks),
            conventions=json.loads(db.conventions),
            created_at=db.created_at,
        )

    def _from_pydantic_project(self, project: Project) -> DBProject:
        return DBProject(
            id=project.id,
            name=project.name,
            path=project.path,
            description=project.description,
            languages=json.dumps(project.languages),
            frameworks=json.dumps(project.frameworks),
            conventions=json.dumps(project.conventions),
            created_at=project.created_at,
        )

    def _to_pydantic_decision(self, db: DBDecision) -> Decision:
        return Decision(
            id=db.id,
            project_id=db.project_id,
            title=db.title,
            rationale=db.rationale,
            alternatives_considered=json.loads(db.alternatives_considered),
            decided_at=db.decided_at,
        )

    def _from_pydantic_decision(self, decision: Decision) -> DBDecision:
        return DBDecision(
            id=decision.id,
            project_id=decision.project_id,
            title=decision.title,
            rationale=decision.rationale,
            alternatives_considered=json.dumps(decision.alternatives_considered),
            decided_at=decision.decided_at,
        )

    def _to_pydantic_preference(self, db: DBUserPreference) -> UserPreference:
        return UserPreference(
            id=db.id,
            key=db.key,
            value=db.value,
            scope=db.scope,
            project_id=db.project_id,
        )

    def _from_pydantic_preference(self, pref: UserPreference) -> DBUserPreference:
        return DBUserPreference(
            id=pref.id,
            key=pref.key,
            value=pref.value,
            scope=pref.scope,
            project_id=pref.project_id,
        )

    # --- Project CRUD ---

    def create_project(self, project: Project) -> Project:
        with self._session() as session:
            db_project = self._from_pydantic_project(project)
            session.add(db_project)
        return project

    def get_project(self, project_id: str) -> Project | None:
        with self._session() as session:
            db_project = session.get(DBProject, project_id)
            return self._to_pydantic_project(db_project) if db_project else None

    def list_projects(self) -> list[Project]:
        with self._session() as session:
            rows = session.execute(select(DBProject)).scalars().all()
            return [self._to_pydantic_project(r) for r in rows]

    def update_project(self, project_id: str, **kwargs: Any) -> Project | None:
        with self._session() as session:
            db_project = session.get(DBProject, project_id)
            if db_project is None:
                return None

            json_fields = {"languages", "frameworks", "conventions"}

            for key, value in kwargs.items():
                if key in json_fields:
                    setattr(db_project, key, json.dumps(value))
                else:
                    setattr(db_project, key, value)

            session.add(db_project)
            return self._to_pydantic_project(db_project)

    def delete_project(self, project_id: str) -> bool:
        with self._session() as session:
            db_project = session.get(DBProject, project_id)
            if db_project is None:
                return False
            session.delete(db_project)
        return True

    # --- Decision CRUD ---

    def create_decision(self, decision: Decision) -> Decision:
        with self._session() as session:
            db_decision = self._from_pydantic_decision(decision)
            session.add(db_decision)
        return decision

    def get_decision(self, decision_id: str) -> Decision | None:
        with self._session() as session:
            db_decision = session.get(DBDecision, decision_id)
            return self._to_pydantic_decision(db_decision) if db_decision else None

    def list_decisions(self, project_id: str | None = None) -> list[Decision]:
        with self._session() as session:
            stmt = select(DBDecision)
            if project_id is not None:
                stmt = stmt.where(DBDecision.project_id == project_id)
            rows = session.execute(stmt).scalars().all()
            return [self._to_pydantic_decision(r) for r in rows]

    # --- Preference CRUD ---

    def get_preference(self, key: str, project_id: str | None = None) -> UserPreference | None:
        with self._session() as session:
            stmt = select(DBUserPreference).where(DBUserPreference.key == key)
            if project_id is not None:
                stmt = stmt.where(DBUserPreference.project_id == project_id)
            else:
                stmt = stmt.where(DBUserPreference.project_id.is_(None))
            db_pref = session.execute(stmt).scalar_one_or_none()
            return self._to_pydantic_preference(db_pref) if db_pref else None

    def set_preference(self, pref: UserPreference) -> UserPreference:
        with self._session() as session:
            stmt = (
                select(DBUserPreference)
                .where(DBUserPreference.key == pref.key)
                .where(DBUserPreference.scope == pref.scope)
            )
            if pref.project_id is not None:
                stmt = stmt.where(DBUserPreference.project_id == pref.project_id)
            else:
                stmt = stmt.where(DBUserPreference.project_id.is_(None))

            existing = session.execute(stmt).scalar_one_or_none()

            if existing is not None:
                existing.value = pref.value
                existing.scope = pref.scope
                existing.project_id = pref.project_id
                session.add(existing)
                result = self._to_pydantic_preference(existing)
            else:
                db_pref = self._from_pydantic_preference(pref)
                session.add(db_pref)
                result = pref

        return result

    def list_preferences(self, project_id: str | None = None) -> list[UserPreference]:
        with self._session() as session:
            stmt = select(DBUserPreference)
            if project_id is not None:
                stmt = stmt.where(DBUserPreference.project_id == project_id)
            rows = session.execute(stmt).scalars().all()
            return [self._to_pydantic_preference(r) for r in rows]

    def delete_preference(self, key: str, project_id: str | None = None) -> bool:
        with self._session() as session:
            stmt = select(DBUserPreference).where(DBUserPreference.key == key)
            if project_id is not None:
                stmt = stmt.where(DBUserPreference.project_id == project_id)
            else:
                stmt = stmt.where(DBUserPreference.project_id.is_(None))
            db_pref = session.execute(stmt).scalar_one_or_none()
            if db_pref is None:
                return False
            session.delete(db_pref)
        return True
