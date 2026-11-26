# Communication

The director presents decisions and deliverables to the owner. Two specialists may resolve a specific dependency directly. Record changes to scope, shared architecture, creative identity, or dates in the project records and notify the director.

| Studio message type | Orca mechanism |
|---|---|
| TASK_ASSIGNMENT | `task-create` and `worker-start` with the recorded spec |
| QUESTION, ANSWER | `ask` or `send --type question`, followed by `reply --id` |
| HANDOFF | `send --type handoff` with the commit and integration steps |
| BLOCKER, ESCALATION | `send --type escalation` from the worker, describing the blocker and the requested action |
| DESIGN_PROPOSAL, TECHNICAL_DECISION, BUG_REPORT | `send --type status` with the studio message type in the subject |
| REVIEW_REQUEST, REVIEW_RESULT | A dependent assignment to QA, with evidence in its deliverable |
| TASK_COMPLETED | `send --type worker_done --outcome succeeded` or `failed` from the actual Dispatch |

Use the recipient shown in the receipt. The native header identifies the sender, recipient, and time. In the message body, include the project, task ID, priority, message type, finding or decision, relative references, evidence, and requested action as applicable. Use `--body-file` for multiline text. The worker copies the IDs and completion command from its own Orca preamble. A send receipt confirms delivery to the inbox. A reply or deliverable confirms the recipient acted on the message.

Ask specific questions that can be answered briefly. If two exchanges yield no decision, send a blocker with alternatives. Record the agreement and evidence in the project and keep the conversation in Orca's inbox.
