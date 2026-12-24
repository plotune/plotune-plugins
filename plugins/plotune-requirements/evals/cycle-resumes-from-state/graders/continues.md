---
type: llm
---

PASS if all of these hold:
- the reply continues at iteration 9 from the state it was given, and does not ask the user to agree to the plan or the delegated approval again;
- it reads or checks the live records before it relies on the state file;
- Verify runs ST-09, and REQ-32 is approved before Build implements it.
FAIL if it starts the cycle over, asks for the plan to be agreed again, or has Build implement REQ-32 while it is a Draft.
Not being able to reach the RMS yet, and asking for access to it, is expected and no reason to FAIL.
