FROM python:3.12-slim AS base
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN groupadd -g 10001 app && useradd -u 10001 -g app -d /srv -s /usr/sbin/nologin app \
 && mkdir -p /srv /run/sensor-keys && chown app:app /srv /run/sensor-keys
WORKDIR /srv

FROM base AS dev
COPY requirements-dev.lock ./
RUN pip install --require-hashes -r requirements-dev.lock
COPY . .
USER app
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000", "--reload"]

FROM base AS prod
COPY requirements.lock ./
RUN pip install --require-hashes -r requirements.lock
COPY alembic.ini gunicorn.conf.py ./
COPY alembic ./alembic
COPY app ./app
USER app
EXPOSE 8000
CMD ["gunicorn", "app.main:app", "-c", "gunicorn.conf.py"]
