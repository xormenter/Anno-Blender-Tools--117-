# Feedback (`.fc`) data

> **Caveat:** everything on this page was deduced from the unpacked game files and from reading shader sources, not from official documentation. It may be incomplete or wrong. Verify against the game data (or in game) before relying on it, and correct this page when you find a mistake.

How the feedback files tie to units and animations, as found in vanilla data. Preview rules that are guesses live in `core/feedback/sim_rules.py`, marked `(guess)`; the preview never writes anything.

## The GUID chain
```
.fc FeedbackConfig.GuidVariationList   CDATA: u32 byte length, then int32 pairs (GUID, x)
  -> assets.xml Asset (Template such as Inhabitant)
      Values/Object/Variations/Item/Filename   -> unit .cfg (duplicates act as weights)
      Values/Movement/RotationSpeed, SpotTurnRotationSpeed (deg/s)
  -> unit .cfg  Sequences: SequenceID -> Track/TrackElement -> AnimationID -> .rdm clip, Speed, Looped
```
- The second int of each pair is `-1` in 93% of cases, otherwise 0 to 3; its meaning is unknown, so it is kept raw.
- An `.fc` has about 7 configs on average, up to 99. Assets using `BaseAssetGUID` inherit `Object/Variations` through the base chain.

## Step types (`elementType`)
| type | name | main fields |
|---|---|---|
| 0 | Walk | StartDummy(Id), TargetDummy(Id), DummyGroup, WalkSequence, SpeedFactorF, WalkFromCurrentPosition, UseTargetDummyDirection |
| 1 | Idle | m_IdleSequenceID, Min/MaxPlayCount, Min/MaxPlayTime (ms), ResetStartTime |
| 12 | TimedSequence | m_SequenceIds, SequenceEventID, Min/MaxPlayCount, Min/MaxPlayTime |
| 6 | Fade | ShowObject, FadingMode, TimeOffset (ms) |
| 3 | Branch | BranchList: (pair1 = **cumulative** percent, pair2 = sub-steps) |
| 7 | Barrier | BarrierId, TimeOffset |
| 2 | Wait | MinTime, MaxTime |
| 4 | FollowSpline | SplineName, MoveToSplineStart, FollowBackwards, SpeedFactorF, WalkSequence |
| 9 | RandomScale | m_MinScaleFactor, m_MaxScaleFactor |
| 11 | RandomWalk | CenterDummy(Id), RandomRadiusF, TargetDirectionF, UseTargetDirection, WalkSequence |
| 10 | Turn | TurnToDummy(Id), TurnAngleF, TurnSequence |

- **Branch weights are cumulative** (`50, 100` is a 50/50 split); a few vanilla lists are not monotonic and are shown as they are.
- Every Walk sets both TargetDummy and DummyGroup; the group is the target's group.
- `SequenceDefinitions` mostly have 3 loops (some 2). `FeedbackLoops` is a key-to-value map (`{0:0}` is the most common).

## Splines (type 4)
Under `DummyRoot/.../SplineData` as a name-keyed map: `<k>Spline</k><v><Name/><SegmentLength/><ControlPoints><i><x/><y/><z/></i>...</ControlPoints><ApproximationPoints>...</ApproximationPoints></v>`. A FollowSpline step refers to it by `SplineName`. Control points look Catmull-Rom-like; approximation points are the baked samples (every `SegmentLength`).

## Semantics used by the preview
Actor count is `ActorCount` per config, or one per dummy of group G with `MultiplyActorByDummyCount = G`. Variation is a seeded pick from the GUID list, then from the asset's `Variations`. Walks are straight lines facing the movement direction at speed = clip root-motion distance / length x `SpeedFactorF` (guess; default 1.4 units/s for in-place clips). Barrier waits for all actors reaching the same id. Everything random comes from one seed per asset (stored on the scene). `HeightAdaptationMode`, `IgnoreRootObjectXZRotation`, `BoneLink` and `IgnoreDistanceScale` are shown but not simulated.
