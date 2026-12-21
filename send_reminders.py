"""Send any customer service reminders that are due, then exit.

The app already checks every 30 minutes while someone is using it. Run this as well
(e.g. from Windows Task Scheduler at 9 am every day, using send_reminders.bat) so
reminders still go out on days nobody opens the app.
"""
import os
import sys

os.chdir(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.getcwd())

from utils import notify, storage  # noqa: E402

notify.IN_BACKGROUND = False
storage.init_storage()
count = notify.run_service_reminders()
print(f"{storage.now_str()}: {count} customer reminder(s) sent.")
