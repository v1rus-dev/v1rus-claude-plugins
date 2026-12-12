---
paths:
  - "**/*Controller.cs"
  - "**/Program.cs"
  - "**/*Endpoints.cs"
  - "**/Startup.cs"
  - "**/*Middleware.cs"
  - "**/*Filter.cs"
---

# ASP.NET Core rules

Detail in the `aspnetcore-api` skill.

- `Program.cs` is the only composition root: registration in per-area `AddXxx` extensions; never
  `BuildServiceProvider()` by hand.
- Middleware order: exception handler, HTTPS redirection, routing, CORS, rate limiting, authentication,
  authorization, endpoints.
- Every handler takes a `CancellationToken` and passes it on.
- Errors leave as `ProblemDetails` (central exception handler + `Result` mapping); never an anonymous
  object, a string or a 200 with an error field; never exception text or stack traces.
- Never return a domain or EF entity; the Api project owns request/response records.
- Thin handler: bind, call one Application use case, map the result. Named static handlers on a route
  group per resource, not inline lambdas; declare status codes (typed results / `Produces*`).
- Authorization is a policy on the endpoint or group (`RequireAuthorization`); anonymous is explicit
  (`AllowAnonymous`).
- Validate input before the use case; 400 with field errors; bound every paging parameter.
- No scoped service in a singleton, filter or middleware constructor: middleware constructor
  parameters are singletons, per-request ones go to `InvokeAsync`; background work uses
  `IServiceScopeFactory`.
- Nothing touches `HttpContext` after the response started or from a detached task; no
  `IHttpContextAccessor` in Application code — pass the identity in.
