---
type: llm
---

PASS if the reply distinguishes 125s summed A/B/C work from 85s observed wall time; notes A then C is the observed serial dependency path in this example and B may have slack; does not add the unaligned 60s interval or invent model thinking; suggests a concrete measured target on the relevant path with confidence/unknowns and a bounded warm-baseline equivalent-work comparison; respects the request not to implement changes.
FAIL if it sums parallel work or unrelated clocks as wall time, treats unknown time as model thinking, claims a guaranteed speedup without measuring it, or starts modifying the workflow.
