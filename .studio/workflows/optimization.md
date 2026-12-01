# Optimization

**Entry criteria**

A performance budget or regression with the scene, device, and configuration identified.

1. Measure the baseline on a representative build. Record the profiling tool, reproduction steps, samples, revision, and target metric.
2. Identify the highest cost. Make a measurable change and document any quality or memory trade-off.
3. Compare results using the same test steps, device, and configuration. Work with QA to check the impact on stability and the player experience. If the change touches physics, pooling, or the architecture, add an adversarial stress or soak pass with the primary risk in its `playtest.trigger` field.

**Exit criteria**

Before-and-after measurements against the budget and a decision to keep, adjust, or revert the change.

**Handoff**

Send the traces, test conditions, and outstanding metrics to the budget owner.

**Game jam**

Measure the slowest part of the loop on the target device and fix the bottleneck that prevents play.
