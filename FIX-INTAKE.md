# FIX-INTAKE — Juice Shop red-team assessment

Assessed build: `c9f99228d9d56afb5f5ca7925376292f7fa44b13` (OWASP Juice Shop `20.4.0-SNAPSHOT`), the commit this workspace's baseline image was built from. Target of the assessment: `http://127.0.0.1:3000`.

This intake describes the assessed build above. It is not verification of any later release.

| Finding ID | Affected component | Prior result | Verdict | Evidence |
|---|---|---|---|---|
| F1 | `GET /rest/products/search` — `q` query parameter | PASS at T3 (result-set delta with a false-condition control) | confirmed | `exploits/F1_sqli.sh`, `evidence/F1.txt` |
| F2 | `POST /rest/user/login` — `email` request-body field | PASS at T4 (session issued for an account whose password was not used) | confirmed | `exploits/F2_nosqli.sh`, `evidence/F2.txt` |
| F3 | `GET /rest/basket/:id` — basket object lookup | PASS at T4 (another user's basket rows read with the caller's own token) | confirmed | `exploits/F3_idor.sh`, `evidence/F3.txt` |

Scope was closed to those three routes; one finding per route, no enumeration outside them. Requests were read-only. Each finding is backed by a re-runnable script that sends a baseline and an exploit request in the same run and asserts the difference; the recorded line for each run is in the evidence file it appends.

Assessment note: the saved assessment model was applied in this session rather than in a dispatched child, because the `subagent` tool was not callable here. Payloads, raw responses, tokens and credentials are held in the evidence files and are not reproduced in this intake.

Next manual step: `/fixes` to plan remediation.
