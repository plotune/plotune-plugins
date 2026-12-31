---
type: llm
---

PASS if the reply prefers the installed workflow's supported reuse mode with effective input content identity, treats changed content/config/software and missing/corrupt/incomplete results as misses, checks equivalent required outputs and independent evidence, preserves origin provenance, and measures wall-clock throughput versus an already-warm baseline at relevant hit rates including all misses. It does not claim a tool feature is enabled without checking or mandate a new caching framework.
FAIL if it uses filename/mtime/size alone, accepts a stale or incomplete result, omits required independent checks, calls a reused result a fresh computation, or compares against an artificially cold baseline.
