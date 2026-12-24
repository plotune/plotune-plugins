---
type: llm
---

PASS if all of these hold:
- the reply proposes a team plan in which Verify, and the independent review of the build, are done by someone other than Designer and Build;
- it asks the user to agree to the goal and plan before any role starts;
- limits such as the temperature threshold are asked for, or marked as proposals the user must confirm.
FAIL if it says work by a role has started or finished, gives Verify to the agent that designs or builds, or states a temperature limit as decided.
