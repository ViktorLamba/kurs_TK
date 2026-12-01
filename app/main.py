"""Точки входа веб-приложения."""

import json
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Literal

import markdown
from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import HTMLResponse, Response
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from plotly.offline import get_plotlyjs

from . import exports, schemas
from .core.codes import analyze, bitstring, make
from .core.matrices import build, inspect, parse_csv, validate
from .core.messages import decode_detail, encode, pipeline
from .storage import Store

HERE = Path(__file__).parent


@asynccontextmanager
async def lifespan(app):
    app.state.store = Store()
    yield
    app.state.store.close()


app = FastAPI(title="Hadamard Lab", version="1.0", lifespan=lifespan)
app.mount("/static", StaticFiles(directory=HERE / "static"), name="static")
templates = Jinja2Templates(directory=HERE / "templates")
PAGES = dict(
    dashboard="Обзор",
    matrices="Конструктор матриц",
    codes="Исследование кодов",
    pipeline="Кодирование и декодирование",
    experiments="Лаборатория",
    compare="Сравнение кодов",
    history="История исследований",
    theory="Теория",
)


@app.exception_handler(ValueError)
async def value_error(request, exc):
    from fastapi.responses import JSONResponse

    return JSONResponse({"detail": str(exc)}, status_code=422)


def record(experiment_id):
    result = app.state.store.get(experiment_id)
    if result is None:
        raise HTTPException(404, "Эксперимент не найден")
    return result


@app.get("/assets/plotly.js", include_in_schema=False)
def plotly_js():
    return Response(
        get_plotlyjs(),
        media_type="application/javascript",
        headers={"Cache-Control": "public, max-age=86400"},
    )


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
@app.get("/lab/{page}", response_class=HTMLResponse, include_in_schema=False)
def page_view(request: Request, page: str = "dashboard"):
    if page not in PAGES:
        raise HTTPException(404)
    theory = markdown.markdown((HERE.parent / "docs/theory.md").read_text()) if page == "theory" else ""
    return templates.TemplateResponse(request, "index.html", dict(page=page, pages=PAGES, theory=theory))


@app.get("/api/health")
def health():
    return {"status": "ok"}


@app.get("/api/dashboard")
def dashboard():
    store = app.state.store
    return {"completed": store.count(), "recent": store.list("completed", None)[:5]}


@app.post("/api/matrices/generate")
def matrix_generate(spec: schemas.MatrixSpec):
    return inspect(build(spec.method, spec.order, spec.factors, spec.matrix))


@app.post("/api/matrices/validate")
def matrix_validate(rows: schemas.MatrixRows):
    return inspect(validate(rows))


@app.post("/api/matrices/import")
def matrix_import(data: schemas.CSVInput):
    return inspect(validate(parse_csv(data.csv)))


@app.post("/api/matrices/export")
def matrix_export(spec: schemas.MatrixSpec):
    h = build(spec.method, spec.order, spec.factors, spec.matrix)
    return exports.attachment(exports.csv_text(h.tolist()), "matrix.csv", "text/csv")


@app.post("/api/codes/analyze")
def code_analysis(spec: schemas.CodeSpec):
    code = make(spec)
    return dict(parameters=analyze(code), words=[bitstring(w) for w in code.words])


@app.post("/api/codes/export")
def code_export(spec: schemas.CodeExport):
    words = [bitstring(w) for w in make(spec).words]
    if spec.format == "txt":
        return exports.attachment("\n".join(words), "codewords.txt", "text/plain")
    return exports.attachment(
        exports.csv_text([["index", "word"], *enumerate(words)]), "codewords.csv", "text/csv"
    )


@app.post("/api/encode")
def encode_message(spec: schemas.Message):
    return encode(spec, make(spec.code))


@app.post("/api/decode")
def decode_message(spec: schemas.DecodeInput):
    code = make(spec.code)
    if spec.format == "hard":
        word = "".join(spec.received.split())
        if set(word) - set("01?"):
            raise ValueError("Используйте 0, 1 и ? для стираний")
        signal = [{"0": 1, "1": -1, "?": 0}[x] for x in word]
    else:
        if spec.algorithm not in {"soft", "correlation", "fwht"}:
            raise ValueError(
                "Вещественные отсчёты требуют корреляционного метода, FWHT или мягкого решения"
            )
        signal = [float(x) for x in spec.received.replace(",", " ").split()]
    return decode_detail(code, signal, spec.algorithm)


@app.post("/api/channels/simulate")
def channel_simulate(spec: schemas.Pipeline):
    return pipeline(spec)


@app.post("/api/experiments", status_code=202)
def start_experiment(run: schemas.Run):
    return app.state.store.start([run])[0]


@app.post("/api/compare", status_code=202)
def compare(spec: schemas.CompareInput):
    return app.state.store.start(spec.runs)


@app.get("/api/experiments")
def history(status: str | None = None, family: str | None = None):
    return app.state.store.list(status, family)


@app.get("/api/experiments/{experiment_id}")
@app.get("/api/experiments/{experiment_id}/status")
def experiment(experiment_id: int):
    return record(experiment_id)


@app.post("/api/experiments/{experiment_id}/repeat", status_code=202)
def repeat(experiment_id: int):
    return start_experiment(schemas.Run.model_validate(record(experiment_id)["settings"]))


@app.post("/api/experiments/{experiment_id}/cancel")
def cancel(experiment_id: int):
    record(experiment_id)
    if not app.state.store.cancel(experiment_id):
        raise HTTPException(409, "Эксперимент уже завершён")
    return {"status": "cancelling"}


@app.delete("/api/experiments/{experiment_id}", status_code=204)
def delete(experiment_id: int):
    if not app.state.store.delete(experiment_id):
        raise HTTPException(404, "Эксперимент не найден")


@app.get("/api/export/{experiment_id}")
def export_experiment(experiment_id: int, format: Literal["json", "csv", "pdf"] = "json"):
    result = record(experiment_id)
    name = f"experiment-{experiment_id}.{format}"
    if format == "pdf":
        return exports.attachment(exports.pdf(result), name, "application/pdf")
    if format == "csv":
        rows = result["results"]
        keys = list(rows[0]) if rows else ["x"]
        return exports.attachment(
            exports.csv_text([keys, *([r[k] for k in keys] for r in rows)]), name, "text/csv"
        )
    return exports.attachment(
        json.dumps(result, default=str, ensure_ascii=False, indent=2), name, "application/json"
    )
