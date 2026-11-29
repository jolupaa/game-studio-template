# Beta

**Entry criteria**

The release scope is fixed and QA has a distributable build.

1. Test the artifact on target devices and in a clean environment. Use the agreed QA matrix to verify installation, controls, critical paths, saves or migrations, and performance.
2. Record severity and evidence. Limit work to stabilization and issues that must be resolved for release.
3. Select a candidate with a traceable revision and artifact. Repeat the smoke tests and high-risk cases on that candidate. Run an adversarial `discovery` pass on the risk areas the beta touched, so blockers surface before the release gate.

**Exit criteria**

A reproducible candidate that meets the agreed criteria and is free of blockers. Document accepted issues and assign owners.

**Handoff**

Pass the candidate, results, distribution requirements, and fix or rollback plan to the release team.

**Game jam**

Freeze new changes and test the final file after downloading or extracting it locally on another device or user profile.
