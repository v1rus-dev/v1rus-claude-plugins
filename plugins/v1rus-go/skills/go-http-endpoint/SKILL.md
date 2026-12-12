---
name: go-http-endpoint
description: |-
  Go HTTP on net/http: ServeMux routes, handlers, middleware, http.Server timeouts, graceful shutdown, health endpoints, outbound http.Client. Load when touching handlers, routing, middleware order, server setup or HTTP clients. Not for gRPC or database-only changes (go-database).
---

Read [reference/http.md](reference/http.md) and `${CLAUDE_PLUGIN_ROOT}/rules/go-core.md`. Match the router and middleware already in the repo; stdlib `ServeMux` is the default for new code. Test handlers with `httptest`. Auth, CORS/CSRF and SSRF are policy decisions: implement the mechanics, flag the policy and suggest an `expert-reviewer` pass with lens `security`.
