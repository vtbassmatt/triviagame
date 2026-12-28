FROM ghcr.io/astral-sh/uv:0.9.26 AS uv

FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PATH="/app/.venv/bin:$PATH" \
    DATABASE_URL=sqlite:////data/db.sqlite3

WORKDIR /app

COPY --from=uv /uv /usr/local/bin/uv
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-dev --group prod --no-install-project --no-python-downloads \
    && groupadd --gid 10001 trivia \
    && useradd --uid 10001 --gid trivia --no-create-home trivia \
    && mkdir -p /data \
    && chown trivia:trivia /data

COPY manage.py ./
COPY gunicorn.conf.py ./
COPY game/ game/
COPY host/ host/
COPY triviagame/ triviagame/

RUN DJANGO_SECRET_KEY=build-only-placeholder ./manage.py collectstatic --noinput

USER 10001:10001
EXPOSE 8000

CMD ["gunicorn", "triviagame.wsgi:application", "--graceful-timeout", "30", "--timeout", "120"]
