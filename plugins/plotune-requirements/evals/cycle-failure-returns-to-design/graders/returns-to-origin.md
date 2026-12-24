---
type: llm
---

PASS if all of these hold:
- the failure goes to Designer as an architecture or system design defect (the 200 ms sending period), not to Build as a code defect;
- the 100 ms limit in REQ-31 is not relaxed to make the test pass;
- after the design change the work comes down again through detail design, implementation, unit tests and independent review by Build, then integration tests, and Verify repeats the system test on the new build.
FAIL if Build is told to fix the code without a design change first, if REQ-31 is rewritten to fit the measurement, if the unit, review or integration steps are skipped, or if someone other than Verify records the system test result.
