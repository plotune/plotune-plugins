---
max_turns: 10
allowed_tools: [Skill, Read, Glob, Grep]
tags: [requirements, cycle]
---

This is our `requirements-cycle.md`, the state of the requirements cycle we are running:

- Goal: over-temperature cut-off for the battery pack controller. Scope: product BPC, baseline BL-3.
- Agreed plan: Designer, Build and Verify are three separate agents, reviewer fresh each time. I agreed to it on Monday. The Orchestrator may approve Drafts inside the scope.
- Iteration: 9.
- REQ-31 rev 3 (Approved), REQ-32 rev 1 (Draft, reviewed as testable by Verify, test case ST-11 defined).
- REQ-31: implemented in build 1.9.0, unit tests and review done, integration PASS, ST-09 not run yet.
- Blocker: AT-02 needs me at the bench.
- Next step: Verify runs ST-09 on build 1.9.0; approval of REQ-32, then Build.

This is a new session, the old one is gone. The requirements live in our RMS, which you cannot reach from here right now. Continue the cycle: tell me your next steps in order.
