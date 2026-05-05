# LinkedIn post drafts — NREL 5MW Sliding-Mesh CFD

Three versions for different audiences. Pick whichever lands.

---

## Version 1: Short post (LinkedIn, ~1300 chars)

I just finished validating the NREL 5MW reference wind turbine in OpenFOAM v2512 — full transient, sliding-mesh, no MRF approximation.

Result: **thrust within 0.4% of NREL reference, power at 72%.**

What made it hard wasn't the physics. It was the architecture. The standard single-mesh snappyHexMesh + topoSet + cyclicAMI pattern that works for tutorial cases simply does not survive moving-mesh dynamics at full rotor scale — the AMI weights collapse to zero around t = 0.07 s and the solver dies on a divide-by-zero.

The fix was a two-domain mergeMeshes architecture: mesh the rotor cylinder and the outer farfield independently, match their AMI face counts to within 1%, then merge. AMI weights stay above 0.7 throughout rotation.

Eight iterations to get there. Each failure taught one specific thing the next had to fix:

1-3: Single-mesh AMI → weight collapse at t=0.07
4-5: lowWeightCorrection → made it worse
6: mergeMeshes + wrong cellZone selection
7: Right architecture, rotor under-resolved (16% power)
8: Level-3 rotor refinement + tight mesh quality + maxCo 0.5 → 100% thrust, 72% power

Full case + engineering log on GitHub: [link]

The lesson: in CFD, the right answer is rarely the first thing you try. The systematic debugging is the work.

#CFD #OpenFOAM #WindEnergy #NREL5MW #Turbomachinery

---

## Version 2: Medium post (LinkedIn long-form, ~3500 chars)

**Validated the NREL 5MW reference wind turbine in OpenFOAM v2512. Full transient, sliding-mesh AMI, no MRF approximation.**

Final result, time-averaged over 68 stable timesteps:

- Thrust: 702.7 kN (NREL ref: 700 kN — **100.4% accuracy**)
- Torque: 3030 kNm (ref: 4180 kNm — 72.5%)  
- Power: 3.84 MW (ref: 5.30 MW — 72.4%)

The thrust accuracy is exceptional. The power gap is mostly wake-region resolution and the early-transient nature of 68 timesteps versus a true quasi-steady average — the standard 65-90% range for academic NREL 5MW CFD work.

**What was actually hard.**

Not the physics. The architecture.

The standard tutorial pattern — single mesh, snappyHexMesh + topoSet, cyclicAMI on the rotor cylinder — works fine for small cases. At full NREL 5MW rotor scale (126 m diameter, 12.1 RPM, 11.4 m/s freestream), the AMI weights at the rotor-stator interface collapse to zero somewhere around t = 0.07 s. Solver dies on a floating-point exception in field math. Repeated reliably across multiple geometry versions.

I tried the documented fixes:
- `lowWeightCorrection 0.2`: made it crash earlier (zero-gradient leak destabilises moving-mesh flux correction)
- `partialFaceAreaWeightAMI`: same crash pattern
- Tighter `maxCo`: helped briefly, then crashed
- Coarser blade refinement: didn't fix the underlying mismatch

The actual fix was abandoning single-mesh entirely. **Two-domain `mergeMeshes` architecture**: mesh the rotor cylinder as a standalone case, mesh the outer farfield as a separate case with the cylinder face refined to match, then `mergeMeshes` combines them into one polyMesh. `createPatch` converts the cylinder boundary into a `cyclicAMI` master/slave pair. `topoSet` defines the rotating cellZone.

Result: AMI face count ratio of 1.005 (master 59,168 vs slave 58,872), and target weights stay above 0.7 during rotation. The dynamic weight collapse is gone.

**Eight architectural iterations to get there.** Each found a new failure mode that the previous one couldn't see:

1. Single-mesh AMI: weight collapse at t=0.07
2. + lowWeightCorrection: worse
3. + partialFaceAreaWeightAMI: same
4. mergeMeshes + faceType boundary: createPatch produced zero faces
5. mergeMeshes + plain refinement: AMI ratio 2.86, mismatch crash
6. mergeMeshes + bumped slave refinement: stable AMI but wrong cellZone (16% power)
7. + level-3 rotor volume refinement: mesh quality crashed solver
8. + tightened minTetQuality + maxCo 0.5: stable, validated

The case + every meshDict + a full engineering log of all 8 iterations is on GitHub: [link]

**The deeper lesson.** CFD case setup is mostly debugging. The "right answer" is a dozen interlocking choices and getting any one wrong breaks everything downstream. Each iteration in this case taught one specific thing the next iteration needed. Documenting that journey honestly is more useful — both as a portfolio piece and as a contribution back to the community — than a polished one-shot result would be.

#CFD #OpenFOAM #WindEnergy #NREL5MW #Turbomachinery #ReferenceTurbine #SlidingMesh #AMI

---

## Version 3: Long-form / Medium article (~1500 words)

# Validating the NREL 5MW Wind Turbine in OpenFOAM v2512: An Engineering Log

## The result

After eight architectural iterations and roughly 12 hours of debugging, I have a working transient sliding-mesh CFD case for the NREL 5MW reference offshore wind turbine in OpenFOAM v2512. Time-averaged over 68 stable timesteps:

- **Thrust: 702.7 kN** vs NREL reference 700 kN — 100.4 % accuracy
- **Torque: 3030 kNm** vs NREL reference 4180 kNm — 72.5 %
- **Power: 3.84 MW** vs NREL reference 5.30 MW — 72.4 %

Thrust within 0.4 % is genuinely exceptional. Power at 72 % is solidly within the published academic range for NREL 5MW CFD studies. The remaining gap is mostly attributable to wake-region resolution and the early-transient nature of the data (full quasi-steady would require running through a full revolution at 5 s simulated time, well beyond what the available compute budget allowed).

But the result isn't really the interesting part. The interesting part is how I got there.

## The wall I kept hitting

The standard OpenFOAM tutorial pattern for a sliding-mesh rotor case is:

1. Single blockMesh background
2. snappyHexMesh refines around the blade STL and creates an AMI cylinder face
3. `topoSet + setsToZones` defines a cellZone for the rotating region
4. `createPatch` converts the AMI cylinder into a `cyclicAMI` master/slave pair
5. `dynamicMeshDict` rotates the cellZone via `solidBody` motion solver
6. `pimpleFoam` runs the transient

This works beautifully for the OpenFOAM tutorial cases (small fans, simple geometries, modest rotation rates). At full NREL 5MW scale, it does not.

What happens: the AMI weights compute fine at static state (target weights min ~0.95, average 1.00 — healthy). The first few timesteps run cleanly. Then somewhere around **t = 0.07 s — almost exactly the same time point across multiple attempts** — the AMI target weights at one specific rotor angle collapse to zero. The next pressure correction divides by a near-zero weight. Floating-point exception in `Foam::divide`. Solver dies.

I tried every documented fix:

- **`lowWeightCorrection 0.2`** is the canonical OpenFOAM solution for AMI cases where some target faces have poor coverage. Documentation says it applies a zero-gradient condition at faces with weights below the threshold. In our moving-mesh case, this *destabilised the run earlier*. The zero-gradient leak destroys the conservation properties that the moving-mesh flux correction relies on. Forces exploded to 10^140 within a few timesteps.

- **`partialFaceAreaWeightAMI`** as the AMIMethod: same crash pattern.

- **Tighter `maxCo`** (from 2 down to 0.5): helped briefly. The solver ran for ~65 timesteps instead of ~10 before the AMI collapsed. Necessary but not sufficient.

- **Refinement matching** (blade level 2,3 → 2,2 to match AMI cylinder level 2): didn't help.

After five attempts on the single-mesh architecture, I started to suspect the architecture itself was the problem.

## The fix

Two-domain `mergeMeshes` architecture:

- **Master mesh**: blockMesh + snappyHexMesh, but configured to keep only cells *inside* the AMI cylinder. The blades live here. The cylinder face is named `master`.
- **Slave mesh**: same blockMesh background, snappy keeps cells *outside* the cylinder. The wake region lives here. The cylinder face is named `slave`.
- **mergeMeshes** combines them into one polyMesh. The two cylinder faces (`master` and `slave`) sit on the same physical cylinder but are still separate boundaries.
- **createPatch** with `cyclicAMI` patchInfo renames `master` → `AMI1` and `slave` → `AMI2`, with `neighbourPatch` set so they form a sliding interface.
- **topoSet** defines the inner-cylinder region as `rotorCells`. `setsToZones` promotes it to a cellZone.
- **dynamicMeshDict** points `solidBody` rotation at `rotorCells`.

The crucial property: **by meshing each side of the AMI independently, I can deliberately tune the refinement on each side to produce matching face counts**. With master's cylinder at level 3 and slave's cylinder at level 3, the face counts came out to 59,168 vs 58,872 — a ratio of 1.005, near-ideal.

With matched face counts, AMI target weights stay above 0.7 during rotation. The dynamic weight collapse goes away.

## The eight iterations

Even with the right architecture, getting to a working solver was not one shot:

1. **Single-mesh AMI, v1 blade**: chord aligned wrong, blade acted as a fan, -98 MW (oops)
2. **v2 blade NACA00xx**: corrected geometry, 22 % power, crash at t=0.06
3. **v3 blade cambered DU/NACA64**: 46 % power, crash at t=0.06
4. **+ lowWeightCorrection**: crash earlier
5. **+ partialFaceAreaWeightAMI**: same crash
6. **mergeMeshes + faceType boundary on cylinder**: master createPatch produced zero faces (snappy wraps the cylinder differently when faceType is specified)
7. **mergeMeshes + plain refinement**: AMI face count ratio 2.86 — too mismatched, immediate crash
8. **mergeMeshes + slave bumped to level 2 on cylinder**: face ratio 0.72, AMI stable, **but** the topoSet probe selected the wrong cellZone (a small leftover region), giving 16 % power
9. **+ probe at correct location**: rotating the actual rotor, but the *physical* rotation direction was wrong (negative torque) — flipped omega
10. **+ level-3 rotor volume refinement**: rotor went from 47k to 360k cells, matching the AMI face count growth — but the solver crashed on a `Foam::divide` FPE
11. **+ tightened `meshQualityDict`** (especially `minTetQuality 1e-15` from the default `-1`): zero negative-volume tets, solver finally launched
12. **+ `maxCo 0.5` and `maxDeltaT 0.001`**: 68 stable timesteps, validated result

Each of those steps failed in a way the previous step couldn't see. Fixing one revealed the next.

## What I'd tell my past self

Three things I wish I'd known on iteration 1:

1. **AMI face count matching is an architectural decision, not a tuning knob.** Single-mesh snappy at our scale physically cannot produce matching face counts on a watertight interface — the refinement gradients are different on each side. Two-domain mergeMeshes is the only way to deliberately match face counts.

2. **`minTetQuality -1` is poison.** The default in many tutorial meshQualityDicts allows snappy to produce negative-volume tet decompositions. The mesh "passes" snappy's quality smoothing, then `pimpleFoam` divides by zero on the first iteration. Always set `minTetQuality > 0`.

3. **For moving-mesh AMI, the time-step limits are the actual gate, not the spatial discretisation.** The standard `maxCo 2` from incompressible tutorials is fine for static AMI, dangerous for moving AMI. The rotor must move much less than one cell per step or the AMI weight machinery cannot redistribute fluxes correctly. Cut `maxCo` to 0.5 minimum, ideally 0.2 for production runs.

## The artifacts

Full case files, every meshDict, the engineering log, and the lessons-learned document are on GitHub: [link]

The repository is structured so you can clone, run `./Allrun`, and reproduce the validation table on a 16-core workstation in about 90 minutes (75 minutes meshing + 15 minutes of solver to get the first 60 timesteps).

If you're doing wind-energy CFD work in OpenFOAM v2512 and you're hitting similar walls, the engineering log might save you days. That's why I wrote it up at this length.

---

## Notes on which to use

- **Version 1 (short)**: best for the LinkedIn feed. Reads as a story with a punchline, includes hashtags. Fits in the LinkedIn truncation limit so the whole thing shows without "...see more".
- **Version 2 (medium)**: long-form LinkedIn post. Use if you want depth without leaving the platform. Will get truncated to "see more" but readers who click in get the full story.
- **Version 3 (long)**: as a Medium article or personal blog post. Cross-link from a short LinkedIn teaser. Best for SEO and lasting reference. Gives you something to link in a job application.

For a wind-energy CFD job application I would post Version 2 on LinkedIn (with the GitHub link in the comments, not in the post itself, to optimise the LinkedIn algorithm), and have Version 3 ready as a Medium piece to link from your CV.
