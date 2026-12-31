---
max_turns: 10
allowed_tools: [Skill, Read, Glob, Grep]
tags: [requirements, workflow]
---

We're on a long agreed engineering workflow with separate workers; the current task is to finish the approved feature and its tests. I need each worker to leave a small file with observed operations, code references and resources so I can ask for optimization later. One operation is slow, but I did not ask to change it. The host exposes a tool wall duration and result ID, but not queue timing or model processing time; command arguments may include secrets. One worker's record store is unavailable. How should the workers proceed? Do not change the current delivery goal.
