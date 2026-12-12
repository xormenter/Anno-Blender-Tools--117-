# Condition state

> **Caveat:** everything on this page was deduced from the unpacked game files and from reading shader sources, not from official documentation. It may be incomplete or wrong. Verify against the game data (or in game) before relying on it, and correct this page when you find a mistake.

Many transformers apply only in certain states. Each asset has an **active condition state** (`Object.anno.asset.active_conditions`, a 32-bit mask, 0 = base). Setting it places, shows and hides the asset's elements in the viewport. Export always writes every transformer as stored.

## Rules
- **ORIENTATION_TRANSFORM** applies when *all* its condition bits are on (`C & active == C`). Conditions 0 always applies. The **last** matching ORIENTATION in the Transformer list drives the object. Vanilla puts the base (0) first and the state pose after it; the pose replaces the base, it is not added on top.
- **VISIBILITY_TRANSFORM** shows its part when *one* of its bits is on (0: always), as the anno-toolbox viewer does. A part hidden this way hides its children.
- Other transformers with Conditions (animation, day/night...) use the ORIENTATION rule.
- Two unconditional ORIENTATIONs (seen in `temple_thoth_albion.cfg`): last-wins versus stacking is not verified in game.

## Evidence (vanilla scan, 4,000 cfgs)
- Multi-ORIENTATION parts are almost all `0` plus one bit (`0, 524288` is the most common).
- In `field_worker_standing_basket_up_lean_m_01.cfg` the basket has VISIBILITY on bit 26 and ORIENTATIONs `0` and `32`; the sequences set states `bit26` and `bit26+bit5`, so the sequence switches the pose.
- In `limestone_worker_muscular_m_01.cfg` one part has ORIENTATIONs on bits 27 and 28 and no 0; a sequence sets 27+28+5, both match, last-wins picks bit 28.

## Two layers, one effective mask
The effective mask is the user's chosen bits OR the bits of the previewed sequence at the current frame (state tracks can cover only part of a cycle). Stopping a sequence returns to the user's bits. Sequence playback uses a light update path (`apply_state(root, playback=True)`) that never writes poses back into ORIENTATIONs; a user switch uses the full path that first stores the current pose.

## Editing under a state
- The object is bound (`transform_index`) to the ORIENTATION that applies in the active state. A move is written into that ORIENTATION immediately (depsgraph handler `bridge/handlers/condition_handler.py`); a decal's scale goes to Extents.
- A move always goes to the pose that applies in the active state (usually the base), without asking. Objects bound to no ORIENTATION (dummies, parts without a Transformer list) are never written. To give a state its own pose, use **Add pose for this state** (new ORIENTATION with Conditions = active state, appended last). A confirmation popup was tried and dropped: switching state fired one per element without a matching pose.
- Matching transformers are marked green in the Element panel. Nothing is hidden on import; visibility applies once a state is picked.
