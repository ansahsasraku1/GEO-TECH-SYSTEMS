COMPANY APP PROJECT STRUCTURE
================================

This ZIP contains the requested project folder structure.

Placeholder files:
- assets/logo.png: replace with the actual company logo.
- data/*.xlsx: empty placeholder Excel files; replace/populate with your actual data.
- Python files: placeholder files ready for implementation.

Folder structure:
company_app/
├── app.py
├── config.py
├── requirements.txt
├── assets/
│   └── logo.png
├── data/
│   ├── users.xlsx
│   ├── customers.xlsx
│   ├── instruments.xlsx
│   ├── jobs.xlsx
│   ├── status_log.xlsx
│   └── attendance.xlsx
├── pages/
│   ├── 1_Reception.py
│   ├── 2_Workshop.py
│   ├── 3_Manager.py
│   ├── 4_Admin.py
│   ├── 5_My_Attendance.py
│   ├── 6_Sign_Attendance.py
│   └── 7_Track_Instrument.py
└── utils/
    ├── auth.py
    ├── storage.py
    ├── attendance.py
    ├── emailer.py
    └── geolocation.py
