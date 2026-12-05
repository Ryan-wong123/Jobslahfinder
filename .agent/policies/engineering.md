# Engineering policy
- Discover existing architecture, conventions, supported platforms, runtime and build commands; prefer the smallest coherent change.
- Respect module boundaries and public interfaces; document consequential architectural decisions in existing plans or ADRs. Avoid speculative abstractions and unrelated refactors.
- Prefer existing dependencies or standard libraries; assess compatibility, maintenance, security and licenses. Update lockfiles through the intended package manager; avoid unapproved major upgrades and untrusted install scripts.
- Separate configuration from logic; document required variables without values, validate configuration, and preserve development/test/staging/production separation.
- Maintain setup, usage, API and architecture documentation alongside changes; record technical debt with impact, rationale and authorized follow-up. Do not silently expand scope.
- Consider backwards compatibility, localization and supported platforms when affected.
