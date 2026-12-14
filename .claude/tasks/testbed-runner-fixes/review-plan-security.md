# Plan review — security lens (expert-reviewer, 2026-12-14)

WARN — 0 critical, 4 major, 6 minor. Findings to fold into architecture-plan.md:

1. (major) Redaction patterns: require bounded width at validate (`sre_parse`/`re._parser` getwidth: min ≥ 1, max ≤ PATTERN_WINDOW); unbounded `+`/`*`/`{n,}` rejected; replaces the empty-match check; makes the window guarantee exact. Test: 64 KB `eyJ…` input against the lab jwt pattern (written with `{1,2048}`).
2. (major) psql single-statement guard is the only barrier to superuser functions (COPY TO PROGRAM, pg_read_file, lo_export): specify the lexer (`--`, nested `/* */`, `'…''…'`, `"…"`, dollar quotes, `U&'…'`), reject unterminated constructs, strip one trailing `;` before wrapping; `pg_parse` raises on empty or non-single-JSON stdout (no fail-open to zero rows); adversarial parity table run against real psql in S7; prefer `\bind … \g` if container psql ≥ 16, lexer as fallback; docs state read-only does not neutralise superuser functions.
3. (major) Only `:'name'` (name = bound param) allowed; reject `:name`, `:"name"`, `:{?name}` outside literals/comments and `::` casts. Docker tests with `1 OR 1=1`.
4. (major) Token-field redaction: key match by case-insensitive suffix regex `(token|secret|password|passwd|api[_-]?key|authorization|jwt|credential)s?$`, whole subtree; built-in raw-text patterns for `Bearer\s+[A-Za-z0-9._~+/=-]{8,512}` and `"token"\s*:\s*"…"` so non-JSON/truncated bodies are covered; header masking by name pattern (adds x-api-key, x-auth-token, x-csrf-token, www-authenticate); `\/` variant in Redactor.encodings.
5. (minor) Excerpt: escape C0/C1 controls except \n \t as \xNN, splitlines + indent every line, label "untrusted response body"; redact at write time (`write_outputs`) not at k_surface time.
6. (minor) SQL guard and param binder inside `pg_query` itself (covers wait, ready, deviation); runtime rejection of `exec` for postgres.
7. (minor) Validate `service` `^[A-Za-z0-9][A-Za-z0-9_.-]*$` and membership in component services; `database`/`user` `^[A-Za-z_][A-Za-z0-9_$]*$`; PGAPPNAME + lock_timeout + idle_in_transaction_session_timeout, best-effort pg_terminate_backend on timeout; cap captured stdout.
8. (minor) Exact `psql_quote` spec (\\, \', \n, \r, \t, other C0/DEL as \xHH, reject NUL and lone surrogates); never write the script to evidence; surface only the first `ERROR:` line; `pg_parse` catches RecursionError/ValueError → PgError.
9. (minor) Lab converter: pass the regex as a param `~ :'pN'`, not spliced.
10. (minor) Pattern and value redaction spans merged as a union over raw text; overlap unit test.

Other lenses: Redactor.add recompiles on every registration (quadratic over long suites); short field values (`true`, `null`) registered as secrets over-redact — minimum length for derived field values.
