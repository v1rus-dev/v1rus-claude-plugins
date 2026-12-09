# Lens: security

Think like an attacker, report like a consultant. Start with a short threat model for the artifact:
what assets it touches, where the trust boundaries are, who can reach it. Then check only the areas
below that apply. Every finding needs a plausible attack scenario — no theoretical risks.

## What to check

- **Secrets.** Hardcoded keys, tokens or credentials in code, config, test fixtures or build files;
  secrets reaching logs, crash reports, analytics, environment dumps or error messages.
- **Client-side storage.** Tokens and credentials only in KeyStore (Android) / Keychain (iOS) /
  HttpOnly+Secure+SameSite cookies (web). SharedPreferences, UserDefaults, plain DataStore,
  localStorage and sessionStorage are not acceptable for them. Encryption at rest: algorithm, key
  management, IV reuse.
- **Auth flows.** OAuth 2.0 / OIDC: PKCE for public clients, `state` checked, correct grant type.
  JWT: algorithm pinned server-side (`none` / HS256-vs-RS256 confusion), expiry enforced, refresh
  token rotated and revoked on logout. Session invalidated server-side, not just forgotten locally.
- **Access control.** Authorization checked on the server for every object access (IDOR), not
  inferred from what the UI shows.
- **Injection and parsing.** SQL / NoSQL / shell / template injection; untrusted deserialization
  (polymorphic Jackson/Gson, `ObjectInputStream`, pickle); path traversal in file names from input;
  SSRF in server-side fetches of user-supplied URLs.
- **Transport.** No disabled certificate validation, no trust-all managers or hostname verifiers
  (often left from debugging); TLS minimum version; pinning only with a rotation plan.
- **Platform surface.**
  - Android: exported components without permission, intent spoofing, `android:debuggable`,
    `android:allowBackup` with sensitive data, WebView with JS + file access or `addJavascriptInterface`.
  - iOS: ATS exceptions, URL-scheme hijacking (prefer universal links), entitlements broader than needed.
  - Web: CSP, CORS with credentials and wildcard origins, clickjacking headers, SRI for third-party scripts.
- **Multiplatform.** In KMP / cross-platform code, a control implemented for one target must exist
  on every target that ships.
- **Supply chain.** New dependency: known CVEs, maintainer, lockfile, where it is fetched from.
- **Accessibility leaks.** Sensitive fields announced by screen readers or captured in
  accessibility snapshots; secure fields must still allow password managers (`autocomplete`).

## Severity mapping

Security findings use the shared scale; put the industry level in the title:
`[CRITICAL]` and `[HIGH]` → **critical**, `[MEDIUM]` → **major**, `[LOW]` and `[INFO]` → **minor**.
Add a reference to every finding: CWE id and/or OWASP (Web or Mobile Top 10) category.

## Rules

- Exploitability over purity. Security through obscurity is never the primary defence.
- Fix suggestions: the simplest secure option that fits the existing code.
- Missing facts that change severity (does the app hold PII? is the endpoint public?) — state the
  assumption explicitly.
