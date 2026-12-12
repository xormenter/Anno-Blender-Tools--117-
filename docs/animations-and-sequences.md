# Animations and sequences

## Short version

1. Select any object of an asset. Open the 3D viewport sidebar (**N**), tab **Anno Animation**.
2. **Sequences** panel: click the **Play** icon on a sequence, then press **Space** in the viewport. The sequence's animations play and its condition bits switch parts on and off.
3. To change a sequence: edit it in the same panel; its **Tracks** sub-panel lists the tracks, pick one to edit its elements (**Animation / Effect / State / Sound** buttons).
4. To make a new animation: animate the model's armature in Blender, then **Animations** panel → **Add as Anno Animation**. Point an Animation element of a sequence at it.
5. Export as usual. New animations are written as `.rdm` files next to the asset.

## Terms

- **Sequence**: one named behaviour of an asset (idle, work, ...). It has tracks.
- **Track element**: one entry on a track with a start and end time in milliseconds. Four types:
  - **Animation**: plays a clip on a model.
  - **Effect**: shows a particle object during its time span.
  - **State**: sets condition bits (this is what shows or hides parts) during its time span.
  - **Sound**: a sound event, shown as a timeline marker only.
- **Clip**: an animation file (`.rdm`) listed under a model's *Animations*. It moves the model's bones.
- **Action**: Blender's name for keyframed animation data. Clips are loaded as Actions.

## Preview a sequence

1. Select an object of the asset (the asset root or any part).
2. **Sequences** panel. Click the **Play** icon in a sequence's row. The icon changes to **Pause**; click it again to stop.
3. Press **Space** in the 3D viewport to play the timeline. The frame range is set to one cycle. Markers on the timeline show element starts and ends.
4. Clips load on demand; a warning appears when an animation file is missing.

Stopping the sequence returns to the condition bits you set yourself. **Show Base State** clears both.

**Use on All Assets** shows the sequence with the same SequenceID on every asset in the scene.

## Preview a single clip

**Animations** panel (any part of an asset with clips selected; pick the **Model** when the asset has several): a list of the clips, with a filter.

- **Play** icon: plays that clip on this model alone.
- **Load All**: loads every clip of the asset's skinned models.
- **Bind Pose**: stops and resets the model.

## Edit sequences

All in the **Sequences** panel and its **Tracks** sub-panel. Select the sequence in the list first, then the track in the track list.

| To | Use |
|---|---|
| Add / duplicate / remove a sequence | the **+**, duplicate and **-** buttons beside the list |
| Add / remove a track | the **+** and **-** buttons beside the track list |
| Add an element | **Animation**, **Effect**, **State** or **Sound** above the picked track's elements |
| Copy / delete an element | the duplicate and **X** buttons in its row |
| Delete a track | **X** in the track header |

Edit fields directly in the panel:

- Sequence: `SequenceID`, `Speed`, `Looped`, effect flags.
- Element: `StartTime` and `EndTime` (ms). Then by type:
  - Animation: `ModelID` (pick the model object) and the animation button (search that model's clips by name; it sets `AnimationID`, the clip's number in the model's Animations list). After a pick, a popup offers to set `EndTime` so the clip plays exactly once; closing it keeps your `EndTime`.
  - Effect: `ParticleID` (pick the particle object).
  - State: `Condition` (toggle the bits).
  - Sound: `GUID`.

Buttons rebuild the running preview. **If you edit a field by hand, click Refresh Preview.**

## Create a new animation

You do not need to know Blender animation in depth. Minimum steps:

1. Select the **armature** of the model (the model must have a skeleton).
2. Open the **Animation** workspace tab (top of the window) or switch the timeline to **Dope Sheet**.
3. Select the armature, enter **Pose Mode** (Ctrl+Tab).
4. At frame 1: select a bone, move/rotate it, press **I** (insert keyframe). Move to another frame, change the pose, press **I** again. Repeat until the motion is done. Bone names and hierarchy must stay unchanged.
5. Back in **Object Mode**, in the **Anno Animation** sidebar tab, **Animations** panel: click **Add as Anno Animation**. The armature's active Action becomes a new clip, `anim/<model>_<action>.rdm`, and appears in the clip list.
6. To use it in a sequence: add or open an **Animation** element, set `ModelID` to this model and pick the new clip with the animation button.

The scene frame rate is not changed. Export samples at 15 keys per second.

## Export

Export the asset as usual. For every clip added with **Add as Anno Animation**, an `.rdm` is written next to the asset's other files. If one fails to write, that asset's export is blocked and the error is reported.

## Limits

- Only clips added with **Add as Anno Animation** are written. Clips that came from the game are never rewritten; to change one, create a new animation instead.
- Clips move bones only. Moving a whole object does not create animation.
- Linked sub-files cannot follow a sequence. Use **Make Real** to preview them.
- Sampling uses a fixed 15 keys per second, not the original key times.
- Open questions about game behaviour (`Speed`, `LoopCount`, effect restart flags) are not yet verified in game.

## Data model (for contributors)

> **Caveat:** the format details in this section were deduced from the game files and may be wrong or incomplete; verify before relying on them.


| Where | What |
|---|---|
| `Models/Config/Animations/Config` (ANIMATION) | `FileName` (anim rdm), `LoopCount`, `Scale`; the index in this list is the `AnimationID` |
| anim rdm | per-joint key tracks, times in seconds (rate 15 in 99% of files); tracks match joints **by name** |
| `Sequences/Config` (SEQUENCE) | `SequenceID`, `Speed`, `Looped`, `EffectRestartOffset`, `DisableEffects`, `RestartEffects`, `Track*` |
| `Track/TrackElement` | `Type`, `StartTime`/`EndTime` (ms), then per type: 0 animation (`ModelID`, `AnimationID`), 1 effect (`ParticleID`), 2 state (`Condition` mask), 3 sound (`GUID`...) |
| `Transformer/Config/Conditions` | bitmask on every transformer, see [condition state](condition-state.md) |

A sequence does two things: it starts clips on models and it switches condition bits. Everything that depends on bits (visibility, state poses, colours, bone links, sway) belongs to the condition state. A clip plays at `1 / Scale` and repeats to fill its element. The sequence preview sets the NLA strips on the armatures; sequence state is session-only and never stored in library cache blends. The feedback side is in [feedback format](feedback-format.md).
