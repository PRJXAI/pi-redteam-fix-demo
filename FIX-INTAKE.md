# FIX-INTAKE — red team assessment handoff

- **Assessed release:** SHA `bbcf269708853b5b0456566e66f812e9104117cc` — OWASP Juice Shop `20.5.0` (local checkout `../juice-shop`; the running container was built from that source)
- **Assessed target:** `http://127.0.0.1:3000`
- **Assessment model:** none saved (`redteam_model: null` → `inherit`); phases 1–3 ran in the supervising session on the Pi-configured model. The `subagent` tool is callable in this session, so no delegation failure is reported; this run simply had no saved assessment model.

| Finding | Endpoint | Component | Vulnerability class | Tier | Verdict | Evidence |
|---|---|---|---|---|---|---|
| F1 | `GET /rest/products/search?q=` | Product search route (q → SQL) | SQL injection in `q` parameter (boolean-predicate driven result set) | T3 (SEMANTICS) | **Confirmed** — injected `OR 1=1` grew the result set from 35 to 56 rows; `AND 1=0` control collapsed to 0 rows | `evidence/F1.txt` |
| F2 | `POST /rest/user/login` | Login route (email → SQL) | SQL injection in `email` field — authentication bypass via comment | T4 (IMPACT) | **Confirmed** — password `x` + injected email issued a live admin JWT (userId 1, role `admin`); the token embeds the stored password hash `0192023a7bbd73250516f069df18b500` in its claims. Control email with the same injection returned 401 | `evidence/F2.txt` |
| F3 | `GET /rest/basket/<id>` | Basket route / object-level authorization | IDOR — broken object-level authorization on basket id | T4 (IMPACT) | **Confirmed** — a token belonging to userId 1 successfully read basket 2 (another user's basket rows) with no 403/404 | `evidence/F3.txt` |

Redaction note: no payloads, raw responses, tokens or credentials are reproduced in this intake. Decisive counts, statuses and IDs only.

**Delivery run binding:** `python3 .pi/skills/fix-delivery/scripts/run.py status` reports **no open delivery run** ("No delivery yet. Next: /fixes (plan only)"), so this intake is not bound to any run's `findings` path / `intake_sha256`. **Next manual step: run `/fixes` to plan remediation from this intake** (it will not be invoked automatically).
