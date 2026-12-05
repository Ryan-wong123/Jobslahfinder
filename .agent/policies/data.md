# Data and migration policy
- Preserve existing data; validate schema and integrity, use versioned migrations where appropriate and assess compatibility, backup and rollback risks.
- Test migrations against safe representative data; never modify production data without explicit authorization. Protect personal data, retention and access controls.
- For ML/data pipelines, record dataset provenance, versions, reproducible configuration, split boundaries, leakage checks, evaluation criteria and limitations; distinguish training and held-out evaluation.
- Verify transformations, migrations, failure recovery and integrity; document unresolved risks.
