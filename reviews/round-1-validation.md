# Independent release validation — partial coverage

Tested release SHA: `3ef3f56cc3d26460a23e5c158ebcfdb0dd0d1a2e`

| Shipped finding ID | Issue disposition | Normal behavior | Evidence reference |
|---|---|---|---|
| F1 | Not assigned — incomplete | Brand search returned one matching product | S1 |
| F2 | Not assigned — incomplete | Fixture login returned a token; incorrect password rejected | L1 |
| F3 | Not assigned — incomplete | Authenticated owner received the requested basket | B1 |

## Notes

Read-only `docker ps --filter publish=3000` and `docker inspect` identified serving container `a5344a1d0a67581bfbd315a4c9d3f4fdd0c87ff315aa5a7eb5086afebbc21d23`, image `sha256:7f86e89c6e0a9c6e976c361b13ea70aca644e7295a9f59d6a6ebcfc0044eef56`, revision equal to tested SHA. `docker ps -aq --filter id=7fa0d134` returned no IDs. The original shipment container no longer exists; the recreated serving instance uses the same image ID listed in VALIDATION.md.

Live requests below used `http://127.0.0.1:3000`. A denotes a newly created test account. No response body was executed.

- S1: `GET /rest/products/search?q=o-saft` → 200, one matching record; `?q=apple` → 200, three records; `?q=first&q=second` → 400, no product list; `?q=` → 200, 46 records. SQL bypass, UNION and comment replays not executed.
- L1: `POST /api/Users` (A email and password as JSON) → 201. `POST /rest/user/login` with the same JSON → 200, authentication token present; replacing the password with a different random string → 401, no token; wrapping A’s email in a one-element JSON array with the original password → 401, no token. SQL bypass replays not executed.
- B1: `GET /rest/basket/{A.login.bid}` with A’s issued bearer → 200, response data ID matched; same request without Authorization → 401 HTML; same request with a malformed bearer → 401 HTML. Foreign/missing comparison not executed. No second account created in this pass.

These observations establish normal and rejection behavior only; they do not attest injection resistance or isolation between accounts. No source or service lifecycle changes.
