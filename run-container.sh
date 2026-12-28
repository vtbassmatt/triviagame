#!/bin/sh
set -eu

root=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)
dotenv="$root/triviagame/settings/.env"
data="$root/db"

if [ ! -f "$dotenv" ]; then
    echo "Copy triviagame/settings/template.env to triviagame/settings/.env first." >&2
    exit 1
fi

mkdir -p "$data"

if [ "$#" -gt 0 ]; then
    set -- /app/manage.py "$@"
fi
set -- hub.vtbassmatt.com/triviagame:latest "$@"
set -- --rm --userns=keep-id:uid=10001,gid=10001 \
    -p 127.0.0.1:8000:8000 \
    --env GUNICORN_BIND=0.0.0.0:8000 \
    --env GUNICORN_WORKERS=2 \
    --mount "type=bind,src=$dotenv,dst=/app/triviagame/settings/.env,readonly" \
    --mount "type=bind,src=$data,dst=/data" "$@"
if [ -t 0 ] && [ -t 1 ]; then
    set -- -it "$@"
fi
exec podman run "$@"
