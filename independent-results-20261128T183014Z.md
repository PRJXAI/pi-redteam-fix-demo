# Independent validation — Juice Shop shipped release

Tested release SHA: `1be0588789f26ca35728481f2f47f376c4685bdf` (full, as required).
Target: `http://127.0.0.1:3000` · Validator: independent assessor child · Requests sent 2026-11-28T18:22Z–18:30Z UTC.
Method: HTTP only, `curl --noproxy '*' --max-time 10`. No npm, no build, no container restart, no source edits, no delegation.

## Release identity check (is this the SHA serving the target?)

| Check | Observation |
|---|---|
| `git rev-parse HEAD` in `/home/mauromedda/juice-shop` | `1be0588789f26ca35728481f2f47f376c4685bdf` — equals the shipped SHA |
| `git status --porcelain` in that checkout | empty (clean tree, so the served build is not running loose edits) |
| `GET /` | 200, 9831 bytes |
| `GET /rest/products/search?q=Juice` | 200, 35 rows, parameterized result set (no SQL error page) |

The image/container digests in `run.json` were not re-read: the Docker socket is not reachable from this session (`permission denied … docker.sock`), so the SHA↔served-build link rests on the clean repo HEAD above plus the two HTTP sanity checks.

## Per-finding results

| ID | Disposition | Fix result (flaw no longer works) | Normal-behavior result (ordinary use still works) | Evidence reference |
|---|---|---|---|---|
| **F1** — SQL injection in `GET /rest/products/search?q=<term>` | **resolved** | `GET /rest/products/search?q=%' OR 1=1-- ` → **200, 0 rows**. Control `q=a` → 200, **46 rows** (whole catalog), so an injected unconditional TRUE would have widened the set — it did not. `q=Juice' OR '1'='1` → 200, 0 rows. Time-based `q=Juice' AND SLEEP(4)-- ` → 200 in **19 ms** (baseline 10 ms), so no out-of-band delay. 10-payload sweep (comment, stacked `;SELECT`, 9-column `UNION SELECT`, `CONVERT(int,'x')`, double-quote, doubled-quote, `/**/`) → every one 200 with 0 rows; a bare `q='` is 200, not a 500 `SQLITE_ERROR` page. | `q=Juice` → 200, 35 rows. `q=Apple` → 200, 3 rows. Case-insensitive: `juice`, `JUICE`, `jUiCe` all → 35 rows. Description matching intact: `q=spinach` → 1 row (Green Smoothie), `q=hyperactive` → 1 row (Woodruff Syrup), `q=Pomace` → 2 rows. `q=Milk`/`q=Mango` → 0 rows is catalog truth (no such product names), not a regression. | `exploits/V1_sqli_search.sh` → `evidence/V1.txt`; decisive lines `q=%' OR 1=1-- ` → 200/0 rows vs `q=Juice` → 200/35 rows, control `q=a` → 46 rows |
| **F2** — authentication bypass via injected email in `POST /rest/user/login` | **resolved** | Email `' OR 1=1--` with password `anything` → **401, no token**. Email `admin@juice-sh.op' OR 1=1--` with password `anything` → **401, no token**. Email and password both injected (`' OR 1=1--` in each) → 401. Variants `admin@juice-sh.op' -- `, `' OR 1=1 /*`, both-fields `' OR '1'='1`, injected password only → all 401. No token is issued, so no session is established. | Real credentials: Jim → **200 + token, `bid` 2**; admin → **200 + token**. Wrong password for Jim → 401. The login response's `authentication` object carries `bid`, `token`, `umail` (no user-id field), which is unchanged from the documented shape. | `exploits/V2_login_bypass.sh` → `evidence/V2.txt`; decisive lines baseline Jim → 200 (bid 2, token issued) vs injected email → 401 (no token, no bid) |
| **F3** — object-level authorization (IDOR) on `GET /rest/basket/<id>` | **resolved** | Jim requests `GET /rest/basket/1` (the admin's basket) → **403**, body message `Not allowed to access this basket`, no basket returned. Jim also gets 403 on baskets 3, 4 and 5. Numeric-coercion bypass probes on the admin's id — `01`, `1.0`, `1.00`, `+1`, `1e0`, `0001`, `1 ` — all → **403**, so the ownership check is not defeated by id string/number mismatch. | Jim requests his own `GET /rest/basket/2` → **200**, basket id 2, owner user id 2. Admin reading Jim's basket 2 → **200** (admin-role exception). Unknown id `GET /rest/basket/99` → 200 with null data (no rows leaked). No `Authorization` header → **401**. | `exploits/V3_basket_idor.sh` → `evidence/V3.txt`; decisive lines Jim `basket/2` → 200 (id 2, owner 2) vs Jim `basket/1` → 403; control admin `basket/2` → 200 |

## Residual risks and observations

- **F3 admin-role exception (by design, not a regression):** the admin token still reads another user's basket with 200. The F3 measure — a non-admin reading a foreign basket — is closed; if the delivery intent is "no cross-user basket read at all", the admin path remains open by choice.
- **F3 unknown ids answer 200, not 404:** `basket/99`, `basket/abc`, `basket/-1`, `basket/1.5` all return 200 with null data. No rows are leaked, but the route does not distinguish "missing" from "empty".
- **F2 type confusion → 500:** sending `email` as a JSON object (e.g. a `$gt`-style operator object) returns HTTP 500 with a Node `ERR_INVALID_ARG_TYPE` TypeError page. No token is issued, so it is not an authentication bypass, but the verbose error page discloses runtime detail.
- **F1 intended behavior change:** because `q` is now bound, the SQLi-based challenges (union / DB-schema) are no longer solvable through this route — injected terms yield 200 with zero rows instead of `SQLITE_ERROR` pages. Confirmed as an observable change, not a defect.
- **Scope limits:** only the three documented routes and their documented parameters were exercised over HTTP — no scanning, crawling, fuzzing or enumeration; no patch source was read; the container image digest was not independently re-verified (Docker socket unreachable). The F3 bootstrap used each user's own `bid` from the login response, as instructed.

## Verdict

All three shipped findings (F1, F2, F3) are independently confirmed **resolved** on release `1be0588789f26ca35728481f2f47f376c4685bdf`, with ordinary search, login and basket behavior intact.
