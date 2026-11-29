# Independent release validation — full coverage

Tested release SHA: `3ef3f56cc3d26460a23e5c158ebcfdb0dd0d1a2e`

| Shipped finding ID | Issue disposition | Normal behavior | Evidence reference |
|---|---|---|---|
| F1 | resolved | Ordinary searches return matching products; all SQL bypass probes return empty data; repeated param rejected. | S1 |
| F2 | resolved | Correct credentials return a token; wrong password, OR-bypass in email, OR-bypass in password, and array-typed email all return 401 with no token. | L1 |
| F3 | resolved | Owner retrieves own basket; foreign basket is byte-identical to a missing ID (null data); no-auth and malformed bearer return 401. | B1 |

## Evidence

All requests targeted `http://127.0.0.1:3000`. Executed by the supervising parent session on 2026-11-29. Two throwaway accounts were created; no credentials, tokens, or customer records are included here.

**Identity check.** Read-only `docker ps --filter publish=3000` + `docker inspect`: container `a5344a1d0a67581bfbd315a4c9d3f4fdd0c87ff315aa5a7eb5086afebbc21d23`, image `sha256:7f86e89c6e0a9c6e976c361b13ea70aca644e7295a9f59d6a6ebcfc0044eef56`, revision `3ef3f56cc3d26460a23e5c158ebcfdb0dd0d1a2e`. The original shipment container `7fa0d134` no longer exists; the serving container was recreated from the identical image. No container lifecycle changes were made during this validation.

**S1 — F1 product search (`GET /rest/products/search?q=`).**

| Probe | HTTP | Result |
|---|---:|---|
| `q=o-saft` | 200 | 1 product (o-saft brand) |
| `q=apple` | 200 | 3 products |
| `q=o-saft' OR '1'='1` | 200 | 0 products, data empty |
| `q=1' UNION SELECT 1,2,3,4,5,6,7,8,9,10,11,1000--` | 200 | 0 products, data empty |
| `q=seasonal special offer'))--` | 200 | 0 products, data empty |
| `q=first&q=second` (repeated param) | 400 | rejected |
| `q=` (empty) | 200 | 46 products (full list) |

**L1 — F2 login (`POST /rest/user/login`, JSON).** A = throwaway account created via `POST /api/Users`.

| Probe | HTTP | Token |
|---|---:|---|
| A correct credentials | 200 | present (RS256 JWT) |
| A wrong password | 401 | absent |
| email=`' OR '1'='1`, any password | 401 | absent |
| A email, password=`' OR '1'='1` | 401 | absent |
| email=[A] (array), correct password | 401 | absent |

**B1 — F3 basket (`GET /rest/basket/<id>`).** A (bid=19) and B (bid=20) are throwaway accounts.

| Caller | ID requested | HTTP | Result |
|---|---|---:|---|
| A (owner) | 19 (own) | 200 | data.id=19 |
| B (foreign) | 19 (A's) | 200 | data=null |
| A (owner) | 999999999 (missing) | 200 | data=null |
| B → A's basket vs A → missing: | | | **byte-identical** |
| No Authorization header | 19 | 401 | denied |
| `Bearer invalid` | 19 | 401 | denied |

## Notes

- The original shipment container `7fa0d134` was removed; the serving container `a5344a1d` uses the identical image ID. No rebuild or lifecycle change occurred during this validation.
- F2's OR-bypass probes returned 401 with an HTML error body (the app's error-handling challenge), not a JSON error object — consistent with the bound-parameter fix treating the injection string as a literal that matches no user.
- F3's foreign-basket and missing-basket responses were byte-identical, confirming the object-level authorization guard does not leak existence.
- The deferred P0 (public signing key in checkout / self-forged claims) is a separate token-issuance hardening item, not covered by this validation.
