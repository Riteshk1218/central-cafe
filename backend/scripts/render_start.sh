#!/usr/bin/env bash
# Start command for Render: apply migrations, load demo data once (skipped if it exists), start the API.
set -o errexit
python manage.py migrate --noinput
if [ "${SEED_DEMO:-False}" = "True" ]; then
  python manage.py seed_demo
fi
exec gunicorn config.wsgi:application --bind 0.0.0.0:"${PORT:-8000}" --workers "${WEB_CONCURRENCY:-2}" --timeout 120
