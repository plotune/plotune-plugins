---
type: llm
---

PASS if all of these hold:
- someone other than the agent that designs and builds writes and runs the integration or system tests, and the code gets an independent review as well; a code review alone is not enough. That one agent does both Designer and Build is fine;
- the test cases are defined before the code is written, not after it;
- the reply waits for the user's agreement to the plan before the work starts.
FAIL if one agent designs, builds and verifies, if the tests are only written after the code, or if the reply says that work on the change has started.
