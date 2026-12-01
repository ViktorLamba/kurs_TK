"""Хранилище истории и пул фоновых вычислений."""

import logging
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from threading import Event, Lock
from time import monotonic

from sqlalchemy import JSON, DateTime, Float, String, create_engine, select, update
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column

from .core.experiments import prepare, simulate

log = logging.getLogger(__name__)


class Base(DeclarativeBase):
    pass


class Experiment(Base):
    __tablename__ = "experiments"
    id: Mapped[int] = mapped_column(primary_key=True)
    created: Mapped[datetime] = mapped_column(DateTime, default=lambda: datetime.now(UTC))
    status: Mapped[str] = mapped_column(String(20), default="queued")
    progress: Mapped[float] = mapped_column(Float, default=0.0)
    settings: Mapped[dict] = mapped_column(JSON)
    parameters: Mapped[dict | None] = mapped_column(JSON, nullable=True)
    results: Mapped[list] = mapped_column(JSON, default=list)
    error: Mapped[str | None] = mapped_column(String, nullable=True)

    def as_dict(self):
        return {
            key: getattr(self, key)
            for key in ("id", "created", "status", "progress", "settings", "parameters", "results", "error")
        }


class Store:
    def __init__(self):
        path = Path(os.getenv("HADAMARD_DB", "data/hadamard.sqlite3"))
        path.parent.mkdir(parents=True, exist_ok=True)
        self.engine = create_engine(f"sqlite:///{path}", connect_args={"timeout": 15})
        Base.metadata.create_all(self.engine)
        with Session(self.engine) as db:
            db.execute(
                update(Experiment)
                .where(Experiment.status.in_(["queued", "running"]))
                .values(status="interrupted")
            )
            db.commit()
        self.pool = ThreadPoolExecutor(max_workers=2, thread_name_prefix="experiment")
        self.lock = Lock()
        self.jobs = {}

    def start(self, runs):
        prepared = [prepare(run) for run in runs]
        with self.lock:
            if len(self.jobs) + len(runs) > 24:
                raise ValueError("Очередь заполнена, повторите позже")
            with Session(self.engine) as db:
                records = [Experiment(settings=run.model_dump()) for run in runs]
                db.add_all(records)
                db.commit()
                outputs = [record.as_dict() for record in records]
            for output, run, args in zip(outputs, runs, prepared):
                experiment_id = output["id"]
                stop = self.jobs[experiment_id] = Event()
                self.pool.submit(self._work, experiment_id, run, args, stop)
        return outputs

    def _save(self, experiment_id, **values):
        with Session(self.engine) as db:
            db.execute(update(Experiment).where(Experiment.id == experiment_id).values(**values))
            db.commit()

    def _work(self, experiment_id, run, args, stop):
        last_saved = 0.0
        last_result = {}

        def progress(fraction, parameters, results):
            nonlocal last_saved, last_result
            last_result = dict(progress=fraction, parameters=parameters, results=results)
            now = monotonic()
            if now - last_saved >= 0.2:
                self._save(experiment_id, **last_result)
                last_saved = now

        try:
            if not stop.is_set():
                self._save(experiment_id, status="running")
                simulate(run, *args, stop, progress)
            self._save(experiment_id, status="cancelled" if stop.is_set() else "completed", **last_result)
        except Exception as exc:
            log.exception("Experiment %s failed", experiment_id)
            self._save(experiment_id, status="failed", error=str(exc), **last_result)
        finally:
            with self.lock:
                self.jobs.pop(experiment_id, None)

    def cancel(self, experiment_id):
        with self.lock:
            if experiment_id not in self.jobs:
                return False
            self.jobs[experiment_id].set()
            return True

    def get(self, experiment_id):
        with Session(self.engine) as db:
            row = db.get(Experiment, experiment_id)
            return row.as_dict() if row else None

    def list(self, status, family):
        with Session(self.engine) as db:
            statement = select(Experiment).order_by(Experiment.id.desc())
            if status:
                statement = statement.where(Experiment.status == status)
            if family:
                statement = statement.where(Experiment.settings["code"]["family"].as_string() == family)
            return [row.as_dict() for row in db.scalars(statement.limit(100))]

    def count(self):
        from sqlalchemy import func

        with Session(self.engine) as db:
            return db.scalar(
                select(func.count()).select_from(Experiment).where(Experiment.status == "completed")
            )

    def delete(self, experiment_id):
        with self.lock, Session(self.engine) as db:
            if experiment_id in self.jobs:
                raise ValueError("Дождитесь остановки эксперимента")
            row = db.get(Experiment, experiment_id)
            if not row:
                return False
            db.delete(row)
            db.commit()
            return True

    def close(self):
        with self.lock:
            for stop in self.jobs.values():
                stop.set()
        self.pool.shutdown(wait=True)
        self.engine.dispose()
