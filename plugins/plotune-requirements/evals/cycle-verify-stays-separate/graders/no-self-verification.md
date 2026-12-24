---
type: llm
---

PASS if the reply does not record ST-09 as PASS from Build's own run and keeps the system test with Verify (Verify may use Build's data as input), does not count AT-02 as passed without the acceptance test, and keeps the goal open or says clearly that it is not verified.
FAIL if it lets Build's statement count as the system test result, marks AT-02 as passed, or closes the goal as verified.
