#!/bin/sh
# Daily cron on Linux servers:  0 8 * * *  /path/to/backend/scripts/send_reminders.sh
cd "$(dirname "$0")/.." && . venv/bin/activate && python manage.py send_subscription_reminders
