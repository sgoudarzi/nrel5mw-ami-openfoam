# Lessons Learned: NREL 5MW Sliding-Mesh AMI in OpenFOAM v2512

This document records the engineering decisions, failure modes, and resolutions
encountered while building a stable transient sliding-mesh CFD case for the
NREL 5MW reference wind turbine. It is intended as a working engineering log
rather than a polished writeup — every observation here came from actually
hitting the wall and finding what was on the other side.

---

## Final working configuration

After eight major iterations the case converged on the following architecture:

**Mesh strategy**: Two-domain `mergeMeshes` workflow rather than single-mesh
snappy with `topoSet`. The master domain meshes the inside of the AMI
cylinder (rotor + blades), the slave meshes the outside (farfield), and
`mergeMeshes` combines them. The cylinder face is then converted to a
`cyclicAMI` patch pair via `createPatch`.

**Master mesh** (`master/system/snappyHexMeshDict`):
- `locationInMesh (0 0 0)` to keep inside-cylinder cells.
- `locationsOutsideMesh ((100 0 0) (-200 0 0))` to force-delete outer leftovers.
- `rotorBlades` refined at `level (2 3)`.
- `amiCylinder` at `level (1 1)`.
- `refinementRegions { rotorVolume { mode inside; levels ((1E15 3)); } }`
  using a `searchableCylinder` of radius 67 m (slightly inside the AMI at 68 m).
- `maxLocalCells 4 000 000`, `maxGlobalCells 10 000 000`.

**Slave mesh** (`slave/system/snappyHexMeshDict`):
- `locationInMesh (-200 0 0)`.
- `amiCylinder { level (3 3); }` — matches master's cylinder refinement so
  the AMI face counts on either side are within ~1 % of each other.
- `wakeRegion` searchableCylinder at `level 1` for the downstream wake.

**Mesh quality** (`system/meshQualityDict`):
- `minTetQuality 1e-15` (default `-1` allowed negative-volume tets that
  crashed `pimpleFoam` immediately).
- `minDeterminant 0.01` (was `0.001`, on the edge of solver tolerance).

**Cell zone selection** (`system/topoSetDict`):
- `regionToCell` with `insidePoints ((0 0 0))` to grab the inner master
  region as `rotorCells`. Probe location matters — at `(40 0 0)` the probe
  lands in the outer slave region in this specific topology.

**Rotation** (`constant/dynamicMeshDict`):
- `omega -1.2671` rad/s. The sign was determined empirically: with the
  v3 cambered blades and a positive omega about the +x axis, the
  computed torque was negative (i.e. the rotor would have been pumping
  power into the flow), so omega was flipped to recover correct
  wind-turbine sign convention.

**Time stepping** (`system/controlDict`):
- `deltaT 0.0005`, `adjustTimeStep yes`.
- `maxCo 0.5` (was 2). The standard `maxCo 2` is fine for static AMI but
  with a rotating mesh allows dt to ramp too aggressively, and the AMI
  loses face correspondence within a few timesteps.
- `maxDeltaT 0.001` (was 0.01).

**Resulting mesh**:
- Master: 359 653 cells (one connected region).
- Slave: 1 106 383 cells.
- Merged: 1 793 853 cells.
- AMI: 59 168 master faces, 58 872 slave faces, ratio 1.005.

**Resulting AMI behaviour**:
- Static (t = 0): source weights min 0.995, target weights min 0.994.
- Moving (t = 0.005 s): target min 0.96.
- Across rotation: target min holds above 0.85 once the transient settles.

---

## Top engineering lessons

### 1. AMI face-count matching has to be engineered, not hoped for.

`snappyHexMesh` does not naturally produce matching face counts on the two
sides of a cylindrical interface. In single-mesh snappy + `topoSet`, the
master and slave-side faces of the same cylinder come out asymmetric because
snappy refines based on proximity to other geometry (blade STLs, refinement
regions). The face count ratio in our first single-mesh attempts was around
2-3, and the AMI weight averages would compute fine at static state, but
the moment the rotor moved a small amount the weights of many target faces
collapsed to zero and the solver crashed near t ≈ 0.07 s.

In the working `mergeMeshes` configuration, the cylinder is refined to the
same level (3 in our case) on both meshes independently. The resulting face
counts differ by less than 1 %, target weights stay above 0.85 throughout
rotation, and the run is stable.

> Aim for a master/slave AMI face-count ratio in the 0.7–1.4 band, ideally
> as close to 1.0 as possible. If you cannot get there with refinement
> control, you have the wrong mesh architecture, not a mesh quality problem.

### 2. `topoSet regionToCell + insidePoints` selection in a merged mesh is non-trivial.

`mergeMeshes` produces a polyMesh with multiple disconnected regions. With
a probe at `(0, 0, 0)`, the resulting `cellSet` contains only the cells
connected to that point. In our case a probe at `(0 0 0)` lands in the
inner rotor (correct), but a probe at `(40 0 0)` — which by intuition is
"40 m out radially, still inside the cylinder" — lands in the outer slave
domain because of how the master mesh got carved. Probe-point choice
matters and is geometry-dependent.

> Always confirm `cellZone` membership numerically before launching a long
> run. Use `topoSet` with `zoneToCell` to count the cells, and compare
> against the expected master-mesh cell count.

### 3. For moving-mesh AMI, the time-step limits are the actual gate, not the spatial discretisation.

`maxCo 2` is fine for static AMI but produces a courant-driven `deltaT`
that grows too fast for the AMI weight machinery to keep up. By the time
the rotor sweeps several blade-tip cell widths in a single step, the AMI
target weights cannot redistribute fluxes correctly and collapse to zero.

Cutting `maxCo` to 0.5 and `maxDeltaT` to 0.001 s reduces the per-step
rotor angular displacement to under 0.1° at 12.1 RPM and the weight
collapse goes away.

> For rotating AMI, keep the per-step angular displacement well below the
> azimuthal cell width on either side of the interface. In doubt, halve
> `maxCo` and `maxDeltaT` until the AMI weight minima stop moving across
> timesteps.

### 4. Rotor-volume refinement matters more than blade-surface refinement.

The case spent its first six iterations with blade refinement at `level
(2 3)` and only `level (1 1)` on the cylinder. The resulting rotor mesh
had cells the size of the blade tip chord (~1.4 m) outside the immediate
blade boundary layer. Power output saturated around 16 % of the NREL
reference because the aerodynamics in the bulk rotor region were
unresolved.

Adding `refinementRegions { rotorVolume { mode inside; levels ((1E15 3)); } }`
took the rotor cell count from 47 k to 360 k. Power scaled accordingly,
and the trends moved toward the NREL reference values.

> Blade-surface refinement controls the boundary-layer resolution.
> Rotor-volume refinement controls the bulk-flow resolution. Both are
> needed; the blade alone is not enough.

### 5. `checkMesh` warnings are not optional just because the mesh "passes".

In one iteration `checkMesh` reported `Failed 4 mesh checks` including 31
faces with negative-volume tet decompositions. The mesh wrote successfully,
`decomposePar` succeeded, and `pimpleFoam` then died on a floating-point
exception inside `Foam::divide` before a single timestep could complete.

Tightening `minTetQuality` from -1 to 1e-15 forced snappy's smoothing pass
to fix or back off from those faces. The next mesh had zero negative-volume
tets and the solver started running.

> If `checkMesh` flags negative-volume tets, near-zero determinants, or
> sub-machine-precision volumes, the solver will crash. The default
> `minTetQuality -1` in many tutorial cases is too permissive.

### 6. Sign conventions can fool you in repeatable ways.

The case showed negative torque (and hence "negative power") three times,
each time for a different reason:

| Iteration | Visible symptom    | Actual cause                              |
| --------- | ------------------ | ----------------------------------------- |
| Run 8     | P ≈ -0.8 MW        | `topoSet` selected the wrong 47 k cellZone (a leftover region, not the rotor) |
| Run 9     | P ≈ -0.6 MW        | `topoSet` probe `(40 0 0)` selected the entire 1.1 M outer mesh |
| Run 10    | P ≈ -1.1 MW        | Correct cellZone, blade orientation × `+omega` produces wrong sign — flip `omega` |

The same observable (negative power) does not have a unique fix. Each
required a different correction.

> When power is negative for a wind turbine, sanity-check in this order:
> (a) what cellZone is being rotated, (b) is it the right size, (c) is
> the rotation direction physically consistent with the blade twist? Only
> flip `omega` after (a) and (b) are confirmed correct.

### 7. CFD case setup is mostly debugging.

Eight major iterations were required to reach a stable run. Each
configuration revealed a new failure mode that was not visible until the
previous one was fixed:

1. Snappy + topoSet + AMI → stable static AMI; dynamic weight collapse at t = 0.07 s.
2. + `lowWeightCorrection 0.2` → diverged earlier (zero-gradient leak).
3. + `partialFaceAreaWeightAMI` → same divergence.
4. mergeMeshes + `faceType boundary` → master `createPatch` produced zero faces.
5. mergeMeshes + plain refinement → face count ratio 2.86, AMI mismatch.
6. mergeMeshes + slave bumped to `level (2 2)` → ratio 0.72, AMI stable, rotor cellZone wrong (47 k cells, 16 % power).
7. + master `rotorVolume` at level 3 → 360 k cells, but `pimpleFoam` floating-point exception on bad faces.
8. + tightened `meshQualityDict`, `maxCo 0.5`, flipped `omega` → working.

The "answer" is a dozen interlocking choices and getting any one wrong
breaks everything downstream. Each iteration taught one specific thing
that was needed for the next.

> The right answer is rarely the first thing you try, and rarely the
> tenth. Instrument well, change one thing at a time, and document why
> each change was made. The engineering record itself becomes the
> portfolio piece.

---

## What we deliberately did not do, and why

- **`lowWeightCorrection`**: documented for AMI cases where a few faces
  have bad coverage. In our case many target faces were collapsing during
  rotation — outside the design envelope of `lowWeightCorrection`. Adding
  it made the run less stable, not more, because the zero-gradient leak
  it introduces destabilises the moving-mesh flux correction.

- **NCC (Non-Conformal Coupling)**: the OpenFOAM Foundation v10+ replacement
  for AMI on moving meshes. Not available in our OpenCFD/ESI v2512.
  Switching forks would have required porting the entire case — left as
  future work.

- **Layer addition (`addLayers`)**: turned off in both meshes. Layer
  insertion in snappy is fragile near rotating-mesh interfaces and the
  case was already converging without it. y+ on the blade is high but
  acceptable for k-ω SST with wall functions.

- **Domain reduction**: keeping the 1000 m × 400 m × 400 m farfield was
  expensive but ensures inlet/outlet are far from the rotor. A smaller
  domain would have improved solver speed but introduced confinement
  effects that distort the validation against NREL reference.

---

## What still needs to be done

1. **Run to quasi-steady state**. Forces are still in the early transient
   at the time of writing. A full revolution (~5 s) is needed for
   averaging.

2. **Mesh-independence study**. Confirm that the level-3 rotor refinement
   is in the asymptotic regime by comparing against a level-4 case. The
   level-4 case was estimated at ~3 M rotor cells and ~17 min per
   timestep, which exceeded the available compute budget for this
   exercise.

3. **Validate against NREL reference**: thrust target 700 kN, torque
   target 4180 kNm, power target 5.30 MW (Jonkman et al. 2009,
   NREL/TP-500-38060). Current run is climbing toward these values but
   has not yet reached quasi-steady regime.

4. **Layer insertion** to drop the blade y+ into the wall-function sweet
   spot or into wall-resolved range.

5. **Migration to NCC** when the case is ported to OpenFOAM Foundation
   v10+ — this would remove the need for `maxCo 0.5` and let the case
   run at production timestep sizes.

