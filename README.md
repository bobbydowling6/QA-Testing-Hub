# QA-Testing-Hub

# Architecture Tree
qa-hub/
├── backend/
│   ├── app/
│   │   ├── main.py            # FastAPI entry point & CORS
│   │   ├── database.py        # PostgreSQL connection & session
│   │   ├── models.py          # SQLAlchemy ORM models
│   │   ├── schemas.py         # Pydantic request/response schemas
│   │   ├── auth.py            # JWT creation, password hashing, RBAC
│   │   └── routers/
│   │       ├── auth_router.py
│   │       ├── suites.py      # Smoke, sanity, regression + GitHub bugs
│   │       ├── ai_cases.py    # Draft test cases from BRD/stories
│   │       ├── load_test.py   # Up to 250 VUs async load runner
│   │       ├── pst_github.py    # Github production issues proxy
│   │       ├── automation.py  # JUnit/Playwright/Selenium/Cypress parser
│   │       └── infosec.py     # 37 pre-release security checks
│   ├── .env
│   └── requirements.txt
└── desktop/
    ├── package.json
    ├── main.js                # Electron main process
    ├── preload.js
    └── renderer/
        ├── login.html
        ├── index.html         # Main dashboard (Release Readiness)
        ├── styles.css
        └── app.js
