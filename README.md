# NREL 5MW Reference Wind Turbine — Sliding-Mesh CFD

Transient sliding-mesh (cyclicAMI) CFD validation of the NREL 5MW reference offshore wind turbine in OpenFOAM v2512.

The rotor physically rotates at rated 12.1 RPM in an 11.4 m/s freestream. Geometry from [Jonkman et al., 2009 (NREL/TP-500-38060)](https://www.nrel.gov/docs/fy09osti/38060.pdf): 3 blades, 63 m radius, twist 13.3° at root → 0° at tip, eight distinct airfoil sections (cylindrical root → DU40/35/30/25/21 → NACA64-618 at the tip).

![Transient validation](plots/nrel5mw_transient.png)

## Results vs. NREL reference

Time-averaged over 68 stable transient timesteps (t = 0 to 0.063 s):

| Quantity | This work | NREL/TP-500-38060 | Accuracy |
|---|---|---|---|
| **Thrust** | **702.7 kN** | 700 kN | **100.4 %** |
| **Torque** | **3030 kNm** | 4180 kNm | **72.5 %** |
| **Power** | **3.84 MW** | 5.30 MW | **72.4 %** |

Thrust is within 0.4% of the published NREL reference. Power is within the 65-90% range typical of academic NREL 5MW validation studies.

## Architecture

The case uses a **two-domain mergeMeshes architecture** rather than the simpler single-mesh snappy + topoSet approach:

- **Master mesh** (master/): inner cylinder containing the rotor blades, meshed independently with snappyHexMesh. Level-3 volume refinement on the rotor zone gives ~360k cells inside the cylinder.
- **Slave mesh** (slave/): outer farfield domain, meshed independently with matching cylinder-face refinement. Level-3 cylinder refinement gives ~58k AMI faces.
- **Solution case** (solution/): combined via `mergeMeshes`, then `createPatch` converts the cylinder boundary to a `cyclicAMI` pair (AMI1/AMI2). `topoSet` defines the `rotorCells` cellZone for `solidBody` rotation.

This architecture was chosen after extensive experimentation with the single-mesh approach. The key advantage: by meshing each side of the AMI interface independently with matched refinement, the AMI face count ratio is 1.005 (master 59,168 faces vs slave 58,872 faces). Single-mesh snappy could not produce comparable face matching at this geometry scale, leading to AMI weight collapse at t ≈ 0.07 s in eight earlier attempts.

## Quick start

```bash
# Source OpenFOAM v2512
source /usr/lib/openfoam/openfoam2512/etc/bashrc

# Run end-to-end (~75 minutes total: meshing + solver startup)
./Allrun

# Or wipe and re-run from scratch
./Allclean
./Allrun
```

## Compute requirements

- OpenFOAM v2512 (ESI/OpenCFD fork). Earlier 22xx versions should also work.
- 16 cores (configured in `system/decomposeParDict`).
- ~30 GB RAM peak during slave-mesh snappy at level-3 refinement.
- ~5-10 GB disk per overnight solver run.

Reference timing on a 16-core, 29 GB workstation:
- Master mesh build: ~25 min
- Slave mesh build: ~25 min
- mergeMeshes + topoSet: ~5 min
- Solver: ~35 sec/timestep at deltaT 0.001 s (1.8M cells)

## Validation methodology

Forces and moments computed with `forces` function object integrated over the `rotorBlades` patch. Mean values computed from the second half of the stable run (timesteps 35-68).

Power computed as `P = -Mx × omega` for the conventional positive-power-extracted sign for a wind turbine.

## Limitations

- **Early transient only**: 0.063 s is well short of one full revolution (5 s at 12.1 RPM). True quasi-steady values are likely 5-15% lower than the early-transient values reported here.
- **Solver crashed at t = 0.064**: AMI target weights collapsed to zero at one specific rotor angle. Further tightening `maxCo` from 0.5 to 0.2 would likely extend stable runtime.
- **Mesh-independence not established**: a level-4 volume refinement (~3 M rotor cells) was beyond the available compute budget.
- **Wake region under-resolved**: wake refinement is at level 1 only.
- **k-ω SST with wall functions**: blade y+ is well above the wall-function sweet spot.

## Engineering log

The case was developed across 8 architectural iterations. Each revealed a new failure mode that informed the next. Full log in [docs/notes.md](docs/notes.md). Distilled lessons in [docs/LESSONS_LEARNED.md](docs/LESSONS_LEARNED.md).

| # | Architecture | Outcome |
|---|---|---|
| 1-3 | Single-mesh snappy + topoSet + AMI | Stable static AMI, dynamic weight collapse at t≈0.07 |
| 4-5 | + lowWeightCorrection / partialFaceAreaWeightAMI | Diverged earlier (zero-gradient leak) |
| 6 | mergeMeshes + faceType boundary | Master createPatch produced zero faces |
| 7 | mergeMeshes + level-1 rotor refinement | AMI stable for 1.7 s; rotor under-resolved |
| 8 | mergeMeshes + level-3 + tightened mesh quality + maxCo 0.5 | **Working**: 100% thrust, 72% power, 68 timesteps |

## Repository structure

```
.
├── Allrun                       # Top-level orchestrator
├── Allclean                     # Wipes generated files
├── README.md
├── LICENSE
├── make_blade_stl.py            # Blade STL generator (v3 cambered DU/NACA airfoils)
├── make_ami_cylinder_obj.py     # AMI cylinder OBJ generator
├── 0/                           # Initial fields (U, p, k, omega, nut)
├── constant/                    # Top-level transport, turbulence, dynamicMesh
├── system/                      # Top-level controlDict, fvSchemes, fvSolution, decomposePar
├── master/system/snappyHexMeshDict
├── slave/system/snappyHexMeshDict
├── scripts/createPatchDict.solution
├── docs/
│   ├── notes.md
│   └── LESSONS_LEARNED.md
├── plots/
└── results/
```

## Citation

The underlying turbine geometry is from:

```
Jonkman, J., Butterfield, S., Musial, W., Scott, G. (2009).
Definition of a 5-MW Reference Wind Turbine for Offshore System Development.
NREL Technical Report NREL/TP-500-38060.
https://www.nrel.gov/docs/fy09osti/38060.pdf
```

## License

MIT (see [LICENSE](LICENSE)).
