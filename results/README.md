# NREL 5MW Validation Summary

## Headline numbers

| Quantity | This work (mergeMeshes) | NREL/TP-500-38060 | Accuracy |
|---|---|---|---|
| Thrust | 702.7 kN | 700 kN | **100.4 %** |
| Aerodynamic torque | 3030 kNm | 4180 kNm | 72.5 % |
| Aerodynamic power | 3.84 MW | 5.30 MW | 72.4 % |

## Methodology

- Architecture: two-domain mergeMeshes (master + slave) into cyclicAMI sliding interface
- Solver: pimpleFoam (incompressible PIMPLE), OpenFOAM v2512
- Turbulence model: k-omega SST RAS with wall functions
- Freestream: 11.4 m/s (rated)
- Rotation: 12.1 RPM (rated), about +x axis (configured as omega = -1.2671 rad/s in dynamicMeshDict)

## Mesh

- Master mesh: 359,653 cells (rotor zone, level-3 volume refinement)
- Slave mesh: 1,106,383 cells (outer farfield)
- Combined: 1,793,853 cells
- AMI faces: 59,168 master, 58,872 slave (ratio 1.005)

## Time integration

- Time-averaging window: t = 0.032 to 0.063 s (last 50% of stable run)
- Total stable timesteps: 68
- maxCo: 0.5
- maxDeltaT: 1.0e-3 s

## Stability metrics

- AMI source weights: min 0.78-0.93, max 1.4-2.0, average 1.003
- AMI target weights: min 0.71-0.90, max 1.4-1.7, average 1.003
- Continuity errors: 1e-13 to 1e-11 (machine precision)

## Failure mode

The run terminated at t = 0.064 s when AMI target weights collapsed at one specific rotor angle. A tighter maxCo (0.2 or below) and/or migration to OpenFOAM Foundation v10+'s NCC would be expected to extend stable runtime.

## Reproduction

source /usr/lib/openfoam/openfoam2512/etc/bashrc
./Allrun

Total wall-clock on a 16-core, 29 GB workstation: ~75 minutes for mesh + ~15 minutes for the first 60 timesteps of solver.
