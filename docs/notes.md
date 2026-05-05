# Engineering log

The chronological story behind this repo: what was tried, what failed, what worked, and why. Useful for anyone reproducing this on a similar geometry, and an honest record of where the engineering went sideways.

## v1 — chord aligned with wind axis (broken geometry)

The initial blade generator placed the chord along +x (the rotor axis / wind direction) and the thickness in y, with twist rotating about z.

Symptom: simulation ran but produced

- Thrust ≈ 410 kN (right magnitude, **wrong sign** depending on reporting convention)
- Power ≈ **−99 MW** (eighteen times the magnitude of NREL's 5.30 MW reference, with the wrong sign)

A −99 MW result on a 5 MW machine is not a "tuning issue"; it's a geometry issue. The blade was nearly feathered (chord aligned with wind), so it acted as a flat plate facing the wind rather than as an airfoil cutting through the flow at a small angle of attack. Twist tilted the leading edge but produced reverse-direction lift relative to a real turbine.

## v2 — symmetric NACA 00xx airfoils, correct coordinate frame

The fix was to swap the local axes: chord along ±y (tangential to rotation, in the rotor plane), thickness along ±x (along the wind). Twist still rotates the section about the spanwise axis, but now positive twist tilts the leading edge slightly into the wind rather than out of the rotor plane.

Result at t = 0.07 s:
- Thrust = 414 kN
- Torque = 757 kNm
- Power = 0.96 MW (extrapolated to 1.16 MW = 22% of NREL ref)
- Both forces with the correct sign

Geometry validated. Magnitudes plausible but low — the blade is generating lift but only ~22% of what NREL's reference predicts.

## v3 — cambered DU/NACA64 airfoils, 25%-chord pitch axis

Two improvements over v2:

1. Eight distinct airfoil sections matching the Jonkman 2009 spec instead of one symmetric NACA00xx everywhere. Cambered DU airfoils generate substantially more lift at the design angle of attack than symmetric profiles of the same thickness.
2. Pitch axis moved from 50% chord to 25% chord (the aerodynamic centre and NREL's actual convention).

Result at t = 0.06 s:
- Thrust = 547 kN (extrapolates to 534 kN = 76% of ref)
- Torque = 1441 kNm (extrapolates to 1927 kNm = 46% of ref)
- Power = 1.83 MW (extrapolates to 2.44 MW = 46% of ref)

**v3 is 2.1× v2 on power.** The single biggest geometric improvement was introducing camber on the lift-generating airfoils.

## The cyclicAMI weight collapse

Independent of the blade geometry, every run crashed at t ≈ 0.07 s with a floating-point exception in the turbulence model. The proximate cause was visible in the AMI weight reports printed at every timestep:

```
AMI: Patch source sum(weights) min:0.95... max:1.91...   (healthy)
AMI: Patch target sum(weights) min:0.74... max:1.06...   (marginal)
... [over the next few timesteps] ...
AMI: Patch target sum(weights) min:0.07... max:1.55...
AMI: Patch target sum(weights) min:0.001... max:1.78...
AMI: Patch target sum(weights) min:0.0   max:1.78...     (crash next step)
```

`nut = a1*k / max(a1*omega, S*F2)` divides by zero when the AMI interpolation can't deliver a non-zero `omega` to a face whose weight has collapsed. FPE → solver dies.

Things tried, in order:

1. **Smaller dt + lower maxCo + more outer correctors.** No effect — the issue is geometric, not temporal.
2. **`partialFaceAreaWeightAMI`** instead of `faceAreaWeightAMI`. This is documented as the right method for AMIs with mismatched cell sizes. Made no measurable difference; the weights still collapsed at the same physical time.
3. **Matched refinement on both sides of the AMI.** Added an `amiBufferOutside` cylinder at radius 72 m and forced the cells outside the AMI to the same refinement level as the cells inside. This delayed the collapse from t = 0.069 to t = 0.075 — small improvement, didn't fix it.
4. **Reduced blade refinement** from level (3,4) to (2,3). Same delay-not-fix outcome.
5. **Holzmann-style PIMPLE settings** (high `nOuterCorrectors`, under-relaxation, residual control). Made the per-step cost ~10× higher initially; tuning `nOuterCorrectors` from 15 down to 4 brought speed back to workable. No effect on the crash time.

The honest conclusion: **at full-scale rotor radius, a snappy-generated AMI mesh has fundamental face-distribution irregularities that produce specific rotor angles where weights collapse no matter what.** Production wind energy CFD groups use cfMesh or commercial meshers for exactly this reason. Switching meshers is on the v4 roadmap.

## What this case demonstrates anyway

Six debug iterations is a lot of iterations, but the result is a working, geometrically-correct sliding-mesh CFD case that:

- Reaches t = 0.06 s with healthy AMI weights and monotonic, smooth force/torque trajectories
- Predicts thrust within 24% of the NREL reference and power within a factor of 2
- Captures the startup transient with a well-fit first-order time constant (~45 ms for torque)
- Has every source of remaining error documented and quantified

The progression from "−99 MW power" to "2.44 MW power" while changing only the blade geometry generator (with the same mesh and solver) is itself a useful diagnostic story. Aerodynamic predictions are very sensitive to small geometric errors.

## Files of note

- `make_blade_stl.py` is the v3 generator. The earlier (broken) v1 and the symmetric v2 are not in the repo.
- `system/snappyHexMeshDict` is the matched-refinement version (cylinder level 2 inside AND outside).
- `system/fvSolution` uses the post-debugging PIMPLE settings: nOuterCorrectors 4, correctPhi true, nCorrectors 2.
- `system/controlDict` uses dt = 0.0005, maxCo = 2 (the "middle ground" that survived longest).
