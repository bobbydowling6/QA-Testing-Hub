from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .database import Base, engine
from .routers import auth_router, ai_cases, load_test, pst_github, automation, infosec, suites

Base.metadata.create_all(bind=engine)

app = FastAPI(title="QA Hub API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

for r in (auth_router.router, ai_cases.router, load_test.router, pst_github.router,
          automation.router, infosec.router, suites.router):
    app.include_router(r)