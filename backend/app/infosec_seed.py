# (code, category, title, description, severity) -- 37 pre-release security checks
INFOSEC_CHECKS = [
    # 1. Authentication & Session Management (6)
    ("INF-01", "Authentication & Session", "Strong password hashing", "Passwords use bcrypt/Argon2 with per-user salt; no plaintext or MD5/SHA1.", "critical"),
    ("INF-02", "Authentication & Session", "MFA / SSO enforced for admins", "Privileged accounts require MFA or corporate SSO before production release.", "high"),
    ("INF-03", "Authentication & Session", "Brute-force & lockout controls", "Login endpoints apply rate limiting, backoff, or account lockout.", "high"),
    ("INF-04", "Authentication & Session", "JWT secret & expiration hygiene", "Tokens signed with strong env-stored key, short TTL, and explicit algorithm check.", "critical"),
    ("INF-05", "Authentication & Session", "Secure cookie/session flags", "Cookies (if used) set HttpOnly, Secure, and SameSite=Lax/Strict.", "high"),
    ("INF-06", "Authentication & Session", "Logout & password reset safety", "Sessions invalidate on logout; reset links expire quickly and are single-use.", "medium"),
    # 2. Authorization & Access Control (5)
    ("INF-07", "Authorization & Access", "Server-side RBAC enforced", "Every protected route checks user role server-side; UI hiding is not relied on.", "critical"),
    ("INF-08", "Authorization & Access", "IDOR / object ownership checks", "Users cannot read/modify another user's or tenant's resources by changing IDs.", "critical"),
    ("INF-09", "Authorization & Access", "Least-privilege DB & API roles", "App uses non-superuser DB credentials and minimal-scope external API tokens.", "high"),
    ("INF-10", "Authorization & Access", "Default-deny routing", "New endpoints require authentication by default unless explicitly public.", "high"),
    ("INF-11", "Authorization & Access", "Admin audit trail", "Sensitive admin actions (role changes, deletes) record actor and timestamp.", "medium"),
    # 3. Input Validation & Injection (6)
    ("INF-12", "Input Validation & Injection", "Parameterized SQL queries", "All DB access uses bound parameters or safe ORM; zero string-concatenated SQL.", "critical"),
    ("INF-13", "Input Validation & Injection", "XSS output encoding", "User-supplied text is escaped or rendered via textContent (no unsafe innerHTML).", "critical"),
    ("INF-14", "Input Validation & Injection", "Strict server-side schema validation", "Request payloads validate types, ranges, enums, and max lengths.", "high"),
    ("INF-15", "Input Validation & Injection", "Safe XML / deserialization", "XML parsers disable external entities (e.g., defusedxml); no unsafe pickle/eval.", "high"),
    ("INF-16", "Input Validation & Injection", "Command & path traversal defense", "No shell=True with user input; file paths normalized inside allowed directory.", "critical"),
    ("INF-17", "Input Validation & Injection", "Upload validation & size limits", "Uploads restrict MIME/extension, file size, and never execute uploaded files.", "high"),
    # 4. Data Protection & Cryptography (6)
    ("INF-18", "Data Protection & Crypto", "No hard-coded secrets in repo", "Secret scan confirms zero API keys, passwords, or private keys in Git history.", "critical"),
    ("INF-19", "Data Protection & Crypto", "TLS 1.2+ in transit", "All production traffic and external API calls enforce HTTPS with valid certs.", "critical"),
    ("INF-20", "Data Protection & Crypto", "Encryption at rest for sensitive data", "Production DB volumes, backups, and secrets stores are encrypted at rest.", "high"),
    ("INF-21", "Data Protection & Crypto", "PII minimization & masking", "Sensitive fields are omitted from unnecessary responses, exports, and logs.", "high"),
    ("INF-22", "Data Protection & Crypto", "Modern cryptographic algorithms", "No deprecated ciphers (DES, RC4, ECB) or weak PRNGs for security tokens.", "high"),
    ("INF-23", "Data Protection & Crypto", "Backup & restore verification", "Encrypted backups run on schedule and a restore drill has been verified.", "medium"),
    # 5. API & Network Security (5)
    ("INF-24", "API & Network Security", "Strict CORS policy", "CORS allows only required origins; wildcard '*' is not paired with credentials.", "high"),
    ("INF-25", "API & Network Security", "Security headers configured", "Responses set CSP, X-Content-Type-Options, X-Frame-Options/frame-ancestors, HSTS.", "medium"),
    ("INF-26", "API & Network Security", "API rate limiting & timeouts", "Public and expensive endpoints enforce request throttling and upstream timeouts.", "high"),
    ("INF-27", "API & Network Security", "SSRF protection", "Outbound URL fetches validate schemes/hosts and block cloud metadata/internal IPs.", "high"),
    ("INF-28", "API & Network Security", "CSRF protection (if cookie-auth)", "State-changing cookie-authenticated requests enforce CSRF tokens or SameSite.", "medium"),
    # 6. Dependencies, Build & Infra (5)
    ("INF-29", "Dependencies & Infra", "No critical/high CVEs in deps", "pip/npm audit reports zero unmitigated critical or high vulnerabilities.", "critical"),
    ("INF-30", "Dependencies & Infra", "Pinned versions & lockfiles", "Dependencies use lockfiles or bounded versions for reproducible builds.", "medium"),
    ("INF-31", "Dependencies & Infra", "Debug mode & dev tools disabled", "Production builds disable verbose stack traces, reloaders, and test backdoors.", "high"),
    ("INF-32", "Dependencies & Infra", "Least-privilege container/OS user", "App services and packaged backends run as non-root users.", "high"),
    ("INF-33", "Dependencies & Infra", "Desktop/Electron hardening", "contextIsolation=true, nodeIntegration=false, safe preload bridge, no remote eval.", "critical"),
    # 7. Logging, Monitoring & Incident Readiness (4)
    ("INF-34", "Logging & Incident Readiness", "Structured security event logging", "Auth failures, permission denials, and critical errors log without secrets.", "medium"),
    ("INF-35", "Logging & Incident Readiness", "Alerting for anomalies & errors", "Alerts trigger on error spikes, latency regressions, or auth abuse patterns.", "medium"),
    ("INF-36", "Logging & Incident Readiness", "Rollback plan tested", "Release has a documented, tested rollback path for app and DB migrations.", "high"),
    ("INF-37", "Logging & Incident Readiness", "Incident response contacts current", "On-call rotation and security escalation contacts are up to date for release.", "medium"),
]


def seed_infosec_templates(conn) -> None:
    with conn.cursor() as cur:
        for code, category, title, description, severity in INFOSEC_CHECKS:
            cur.execute(
                """
                INSERT INTO infosec_check_templates (code, category, title, description, severity)
                VALUES (%s, %s, %s, %s, %s)
                ON CONFLICT (code) DO UPDATE
                SET category = EXCLUDED.category,
                    title = EXCLUDED.title,
                    description = EXCLUDED.description,
                    severity = EXCLUDED.severity
                """,
                (code, category, title, description, severity),
            )


def ensure_project_infosec_checks(cur, project_id: int) -> None:
    cur.execute(
        """
        INSERT INTO project_infosec_checks (project_id, template_id)
        SELECT %s, id FROM infosec_check_templates
        ON CONFLICT (project_id, template_id) DO NOTHING
        """,
        (project_id,),
    )