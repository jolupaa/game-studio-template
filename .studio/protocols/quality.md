# Acceptance and review

Specify the observable outcome, edge cases, and reproducible check in each task brief. A deliverable includes the version, the steps performed, their results, and any outstanding work. The director reviews the files and evidence before clearing the deliverable for integration.

QA starts from the version that integrates the related changes. Reproduce the test, check for a relevant regression, classify failures, and record the environment. The author fixes the defect in a separate task, and QA verifies the fix and the original case. Allow one correction attempt per cycle, up to the limit specified in settings. Once that limit is reached, the director decides whether to reduce scope, change approach, or escalate. Keep the defect open until there is evidence of a fix.

For a playable mechanic, require direct interaction and human observation if the hypothesis concerns fun, readability, or accessibility. For a documentation change, a reproducible walkthrough of the instructions or installation may suffice. Record the review outcome in `studio-project/` with the commit, evidence, and accepted risks.
