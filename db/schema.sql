-- QA Hub PostgreSQL Schema (13 normalized tables)

CREATE TABLE IF NOT EXISTS roles (
    id          SERIAL PRIMARY KEY,
    name        TEXT UNIQUE NOT NULL CHECK (name IN ('admin', 'user')),
    description TEXT NOT NULL DEFAULT ''
);

INSERT INTO roles (name, description) VALUES
    ('admin', 'Full access to all projects, users, and QA data'),
    ('user',  'Access restricted to own projects and data')
ON CONFLICT (name) DO NOTHING;

CREATE TABLE IF NOT EXISTS users (
    id            SERIAL PRIMARY KEY,
    email         TEXT UNIQUE NOT NULL,
    full_name     TEXT NOT NULL,
    password_hash TEXT NOT NULL,
    role_id       INTEGER NOT NULL REFERENCES roles(id),
    is_active     BOOLEAN NOT NULL DEFAULT TRUE,
    created_at    TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS projects (
    id                     SERIAL PRIMARY KEY,
    owner_id               INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
    name                   TEXT NOT NULL,
    description            TEXT NOT NULL DEFAULT '',
    github_repo            TEXT NOT NULL DEFAULT '',       -- e.g. owner/repo
    github_project_node_id TEXT NOT NULL DEFAULT '',       -- optional GitHub Projects v2 node ID (PVT_...)
    pst_label              TEXT NOT NULL DEFAULT 'production',
    created_at             TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS test_suites (
    id          SERIAL PRIMARY KEY,
    project_id  INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    name        TEXT NOT NULL,
    suite_type  TEXT NOT NULL CHECK (suite_type IN ('smoke', 'sanity', 'regression')),
    description TEXT NOT NULL DEFAULT '',
    created_by  INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS test_cases (
    id              SERIAL PRIMARY KEY,
    suite_id        INTEGER NOT NULL REFERENCES test_suites(id) ON DELETE CASCADE,
    title           TEXT NOT NULL,
    description     TEXT NOT NULL DEFAULT '',
    preconditions   TEXT NOT NULL DEFAULT '',
    steps           TEXT NOT NULL DEFAULT '',
    expected_result TEXT NOT NULL DEFAULT '',
    priority        TEXT NOT NULL DEFAULT 'medium' CHECK (priority IN ('critical', 'high', 'medium', 'low')),
    source          TEXT NOT NULL DEFAULT 'manual' CHECK (source IN ('manual', 'ai')),
    created_by      INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at      TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS test_runs (
    id           SERIAL PRIMARY KEY,
    project_id   INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    suite_id     INTEGER NOT NULL REFERENCES test_suites(id) ON DELETE CASCADE,
    name         TEXT NOT NULL,
    environment  TEXT NOT NULL DEFAULT 'staging',
    status       TEXT NOT NULL DEFAULT 'in_progress' CHECK (status IN ('in_progress', 'completed')),
    triggered_by INTEGER REFERENCES users(id) ON DELETE SET NULL,
    started_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    completed_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS github_issues (
    id             SERIAL PRIMARY KEY,
    project_id     INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    issue_number   INTEGER NOT NULL,
    title          TEXT NOT NULL,
    body           TEXT NOT NULL DEFAULT '',
    state          TEXT NOT NULL DEFAULT 'open',
    issue_type     TEXT NOT NULL DEFAULT 'bug' CHECK (issue_type IN ('bug', 'pst')),
    severity       TEXT NOT NULL DEFAULT 'medium' CHECK (severity IN ('critical', 'high', 'medium', 'low')),
    labels         TEXT[] NOT NULL DEFAULT '{}',
    assignee       TEXT NOT NULL DEFAULT '',
    project_status TEXT NOT NULL DEFAULT '',
    html_url       TEXT NOT NULL DEFAULT '',
    synced_at      TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (project_id, issue_number)
);

CREATE TABLE IF NOT EXISTS test_results (
    id              SERIAL PRIMARY KEY,
    run_id          INTEGER NOT NULL REFERENCES test_runs(id) ON DELETE CASCADE,
    test_case_id    INTEGER NOT NULL REFERENCES test_cases(id) ON DELETE CASCADE,
    status          TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'pass', 'fail', 'blocked', 'skipped')),
    notes           TEXT NOT NULL DEFAULT '',
    github_issue_id INTEGER REFERENCES github_issues(id) ON DELETE SET NULL,
    executed_by     INTEGER REFERENCES users(id) ON DELETE SET NULL,
    executed_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (run_id, test_case_id)
);

CREATE TABLE IF NOT EXISTS load_tests (
    id                 SERIAL PRIMARY KEY,
    project_id         INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    target_url         TEXT NOT NULL,
    http_method        TEXT NOT NULL DEFAULT 'GET',
    virtual_users      INTEGER NOT NULL CHECK (virtual_users BETWEEN 1 AND 250),
    duration_seconds   INTEGER NOT NULL CHECK (duration_seconds BETWEEN 1 AND 120),
    max_error_rate_pct NUMERIC(5,2) NOT NULL DEFAULT 1.00,
    max_p95_ms         NUMERIC(10,2) NOT NULL DEFAULT 1000.00,
    total_requests     INTEGER NOT NULL DEFAULT 0,
    success_count      INTEGER NOT NULL DEFAULT 0,
    failure_count      INTEGER NOT NULL DEFAULT 0,
    rps                NUMERIC(10,2) NOT NULL DEFAULT 0,
    error_rate_pct     NUMERIC(6,2) NOT NULL DEFAULT 0,
    min_ms             NUMERIC(10,2) NOT NULL DEFAULT 0,
    avg_ms             NUMERIC(10,2) NOT NULL DEFAULT 0,
    p50_ms             NUMERIC(10,2) NOT NULL DEFAULT 0,
    p95_ms             NUMERIC(10,2) NOT NULL DEFAULT 0,
    p99_ms             NUMERIC(10,2) NOT NULL DEFAULT 0,
    max_ms             NUMERIC(10,2) NOT NULL DEFAULT 0,
    status_codes       JSONB NOT NULL DEFAULT '{}'::jsonb,
    passed             BOOLEAN NOT NULL DEFAULT FALSE,
    created_by         INTEGER REFERENCES users(id) ON DELETE SET NULL,
    created_at         TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS automation_runs (
    id            SERIAL PRIMARY KEY,
    project_id    INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    framework     TEXT NOT NULL CHECK (framework IN ('playwright', 'selenium', 'cypress', 'junit')),
    run_name      TEXT NOT NULL,
    total_tests   INTEGER NOT NULL DEFAULT 0,
    passed_tests  INTEGER NOT NULL DEFAULT 0,
    failed_tests  INTEGER NOT NULL DEFAULT 0,
    skipped_tests INTEGER NOT NULL DEFAULT 0,
    duration_ms   INTEGER NOT NULL DEFAULT 0,
    pass_rate_pct NUMERIC(6,2) NOT NULL DEFAULT 0,
    imported_by   INTEGER REFERENCES users(id) ON DELETE SET NULL,
    imported_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS automation_results (
    id                SERIAL PRIMARY KEY,
    automation_run_id INTEGER NOT NULL REFERENCES automation_runs(id) ON DELETE CASCADE,
    suite_name        TEXT NOT NULL DEFAULT '',
    test_name         TEXT NOT NULL,
    status            TEXT NOT NULL CHECK (status IN ('passed', 'failed', 'skipped')),
    duration_ms       INTEGER NOT NULL DEFAULT 0,
    error_message     TEXT NOT NULL DEFAULT ''
);

CREATE TABLE IF NOT EXISTS infosec_check_templates (
    id          SERIAL PRIMARY KEY,
    code        TEXT UNIQUE NOT NULL,
    category    TEXT NOT NULL,
    title       TEXT NOT NULL,
    description TEXT NOT NULL,
    severity    TEXT NOT NULL CHECK (severity IN ('critical', 'high', 'medium'))
);

CREATE TABLE IF NOT EXISTS project_infosec_checks (
    id          SERIAL PRIMARY KEY,
    project_id  INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    template_id INTEGER NOT NULL REFERENCES infosec_check_templates(id) ON DELETE CASCADE,
    status      TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'pass', 'fail', 'na')),
    evidence    TEXT NOT NULL DEFAULT '',
    updated_by  INTEGER REFERENCES users(id) ON DELETE SET NULL,
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    UNIQUE (project_id, template_id)
);

CREATE INDEX IF NOT EXISTS idx_projects_owner ON projects(owner_id);
CREATE INDEX IF NOT EXISTS idx_suites_project ON test_suites(project_id);
CREATE INDEX IF NOT EXISTS idx_cases_suite ON test_cases(suite_id);
CREATE INDEX IF NOT EXISTS idx_runs_project ON test_runs(project_id);
CREATE INDEX IF NOT EXISTS idx_results_run ON test_results(run_id);
CREATE INDEX IF NOT EXISTS idx_issues_project_type ON github_issues(project_id, issue_type, state);
CREATE INDEX IF NOT EXISTS idx_load_tests_project ON load_tests(project_id, created_at DESC);
CREATE INDEX IF NOT EXISTS idx_auto_runs_project ON automation_runs(project_id, imported_at DESC);
CREATE INDEX IF NOT EXISTS idx_infosec_project ON project_infosec_checks(project_id);