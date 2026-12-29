# Testing Architecture 

qa-testing-hub/
├── .env.example
├── .gitignore
├── db/
│   └── schema.sql
├── backend/
│   ├── requirements.txt
│   ├── run_server.py
│   └── app/
│       ├── __init__.py
│       ├── config.py
│       ├── db.py
│       ├── security.py
│       ├── infosec_seed.py
│       ├── services.py
│       ├── routers_core.py
│       ├── routers_features.py
│       └── main.py
├── frontend/
│   ├── index.html
│   ├── styles.css
│   └── app.js
└── desktop/
    ├── package.json
    ├── main.js
    └── preload.js
