# Container deployment

The `Containerfile` builds a Python 3.15 image with Gunicorn 27.0.1, using uv 0.14.0
to install the locked dependencies (including the `prod` group). Run
`sh build-container.sh` for the local container host's architecture, or
`sh build-container.sh amd64` to select an architecture. This builds locally
without pushing. A build from a dirty checkout uses a `-working` suffix on its
commit tag. The image's `COMMIT_HASH` is the short commit hash, with `-working`
appended for a dirty checkout; `DEPLOY_REF` is the current Git ref.

The app uses Django 6.1.4 with Debug Toolbar 9.0 and Guardian 3.5.4 for
compatibility. Django 6.1 requires SQLite 3.37 or newer, including for local
runs. Its admin form layout has changed, and Guardian now filters admin lists
by permissions and enforces complete permission sets and active users.
Grant any missing permissions explicitly rather than enabling legacy fallbacks.

`sqlparse` is a dependency of both Django and Debug Toolbar. The lockfile uses
0.6.1, its final upstream release, which includes the latest upstream security
fixes. Track [Django's maintenance discussion](https://forum.djangoproject.com/t/sqlparse-is-no-longer-maintained-implications-for-django/46346)
for a supported successor; removing Debug Toolbar alone does not remove this dependency.

For local use, copy `triviagame/settings/template.env` to
`triviagame/settings/.env` and set a development secret. After building, run
`sh run-container.sh migrate --noinput`, then `sh run-container.sh` to serve
the app at `http://127.0.0.1:8000/`. Additional arguments are passed to
`manage.py`, for example `sh run-container.sh createsuperuser`. The helper
mounts the settings file read-only and shares `db/db.sqlite3` with bare
runserver. If you have an existing `db.sqlite3` in the project root, stop the
app, back it up, and move it to `db/db.sqlite3` before starting either mode.
The helper maps the current user to the image's UID/GID so the database
directory is writable.

To release from a clean checkout with Podman and registry credentials
configured, run `sh release-container.sh`. Like Beer Tracker's release process,
this builds for Linux amd64 and pushes to `hub.vtbassmatt.com`; it publishes
`hub.vtbassmatt.com/triviagame:latest` and
`hub.vtbassmatt.com/triviagame:sha-<full-commit-sha>`. Verify that the desired
image has been published before deploying, and pin a tested tag or digest.

The container runs as UID/GID 10001. Gunicorn accepts a systemd-activated
socket; otherwise it binds to `GUNICORN_BIND` (default `0.0.0.0:8000`).
`GUNICORN_WORKERS` and `LOG_LEVEL` control workers and logging. Supply
`DJANGO_SECRET_KEY` securely at runtime, keep it stable across releases, and set
`ALLOWED_HOSTS` to a comma-separated list of public hostnames. `DEBUG` defaults
to false; the development key in `template.env` must not be used in production.
HTTPS CSRF trusted origins are derived from `ALLOWED_HOSTS`. Terminate HTTPS at a
reverse proxy and forward requests to the container; do not expose Gunicorn
directly to the Internet. With TCP, map the container port to an available
loopback-only host port. With socket activation, configure the container runtime
to pass the listening socket to Gunicorn and restrict access to trusted proxies.
SELinux policy must permit Gunicorn to use the inherited socket; verify this
with the deployment's actual socket and container labels.

Gunicorn's control socket is disabled: the non-root container user has no home
directory, and this deployment does not need a new management endpoint. Use
signals for management (`HUP` for worker reloads, `TERM` for graceful shutdown).
Gunicorn may warn that Django supplied body bytes for a `HEAD` response. It
correctly drops those bytes; this is a
[known Django/Gunicorn logging issue](https://code.djangoproject.com/ticket/37512),
not a failed request. Do not relax HTTP parsing or suppress other server errors.

Keep HTTP forwarding (`proxy_pass` in nginx). Gunicorn also supports the
[uWSGI binary protocol](https://gunicorn.org/uwsgi/), but using it requires
`protocol = "uwsgi"` in Gunicorn and matching `uwsgi_pass` / `uwsgi_params`
configuration in nginx. Restrict TCP access with `--uwsgi-allow-from` to trusted
proxies; Unix sockets instead require filesystem access restrictions. This is
separate from choosing TCP versus Unix sockets: HTTP `proxy_pass` can also use a
Unix socket. No performance benefit has been measured for this app, so changing
protocols adds configuration and testing costs without a demonstrated need.

Mount persistent, writable storage at `/data`: the default `DATABASE_URL` is
`sqlite:////data/db.sqlite3`. Preserve and back up the existing database during
migration. `DATABASE_URL` can be overridden, but the image does not include
drivers for PostgreSQL or MySQL. SQLite's directory must be writable for journal
files as well as the database.

The container collects static assets at build time and serves them at `/static/`
through WhiteNoise with Brotli and gzip compression. Route `/static/` to the
application; no shared static mount or runtime collection is needed. Leave
`STATIC_DIR` unset at runtime so it points to the assets included in the image.

The `/data` mount must be writable by container UID/GID 10001, accounting for
any rootless UID mapping. Before starting a new release, run migrations as a
one-off container from the same image, with the same environment and data mount:

```
./manage.py migrate --noinput
```

The image does not run migrations automatically; do not run concurrent migrations.
`COMMIT_HASH` and `DEPLOY_REF` are display metadata and can be overridden at
runtime if needed. The footer also shows the running Python and Django versions, detected
when Django loads its settings at startup, both locally and in the container.
