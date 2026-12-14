@echo off
REM Sends subscription renewal reminders and expires plans after the grace period.
REM Schedule this daily with Windows Task Scheduler (see README).
cd /d %~dp0..
call venv\Scripts\activate.bat
python manage.py send_subscription_reminders
