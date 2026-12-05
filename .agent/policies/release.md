# CI/CD and release policy
- Inspect and preserve existing pipelines, build/test gates and branch policies. Do not bypass failed CI, signing or mandatory approvals.
- Verify packaging, production builds, deployment prerequisites, configuration, migration and rollback procedures when applicable; distinguish dry runs from live deployment.
- Maintain relevant release notes, versioning and setup documentation. Record unavailable infrastructure or operational verification.
- Publication, merging, release, deployment and production changes require their own authorization. Verify outgoing Git identity and messages under AGENTS.md; platform metadata may be outside local control.
