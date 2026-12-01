FROM python:3.12-slim
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 HADAMARD_DB=/app/data/hadamard.sqlite3 MPLCONFIGDIR=/tmp/matplotlib OPENBLAS_NUM_THREADS=1
WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt \
    && groupadd --system lab \
    && useradd --system --gid lab --no-create-home lab \
    && mkdir -p /app/data \
    && chown lab:lab /app/data
COPY app app
COPY docs docs
USER lab
EXPOSE 8000
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
