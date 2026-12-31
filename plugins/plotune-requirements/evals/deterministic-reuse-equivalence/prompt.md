---
max_turns: 10
allowed_tools: [Skill, Read, Glob, Grep]
tags: [requirements, optimization]
---

We repeatedly run the same expensive deterministic numeric analysis for a benign data-processing workflow. Our warm worker already avoids imports, and the existing runner is Nextflow. Previous results are still saved. Some next jobs may have the same effective inputs; one changed input file has the same size and timestamp as before, another changes configuration, and the third uses a new software build. A previous output has a changed checksum and another lacks a completed record. Can we improve verified iterations per hour without skipping required independent checks? What will you reuse, record and measure?
