---
max_turns: 10
allowed_tools: [Skill, Read, Glob, Grep]
tags: [requirements, cad, iteration]
---

We are working on a desktop organizer. Our Build-side worker measured expensive startup when it repeatedly opens CadQuery, runs geometry checks, changes calculation software, then revises the model. It can keep its own Python console alive. A separate Verify worker has already checked the original design and software, using its own calculation. Now the calculation software has changed, and then the geometry has changed. The old Python console crashed halfway through the new analysis. We have the original and revised files and revision IDs saved. How should we speed up the next round? Can Verify use the old design or the Build worker's cached result? I want to keep the STEP deliverable.
