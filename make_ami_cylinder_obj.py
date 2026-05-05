#!/usr/bin/env python3
"""
Generate amiCylinder.obj - a closed cylinder for the AMI sliding-mesh interface.

Format and topology mirror OpenFOAM's propeller tutorial cylinder
(/usr/lib/openfoam/openfoam2512/tutorials/.../resources/geometry/propeller/innerCylinderSmall.obj.gz).

Cylinder geometry (axis = x = wind direction):
  R = 68 m, x in [-5, +5] m
  N_THETA = 24 (24-sided regular polygon -- snappy will refine the surface
               from this base anyway, so don't over-resolve here)

Topology:
  - 24 outer-ring vertices at x=X1
  - 24 outer-ring vertices at x=X2
  - 1 cap-centre vertex at x=X1
  - 1 cap-centre vertex at x=X2
  - Side wall: 24 quads, each split into 2 triangles -> 48 triangles
  - Cap X1 : 24 fan triangles (outward normal = -x)
  - Cap X2 : 24 fan triangles (outward normal = +x)
  Total: 50 vertices, 96 triangles -- closed manifold, all outward normals.
"""

import math, os, sys
from collections import defaultdict

R       = 68.0
X1      = -5.0
X2      =  5.0
N_THETA = 24


def generate():
    # Vertex layout (1-based index for OBJ):
    #   1 .. N_THETA            : ring at x = X1
    #   N_THETA+1 .. 2*N_THETA  : ring at x = X2
    #   2*N_THETA + 1           : cap centre at X1
    #   2*N_THETA + 2           : cap centre at X2
    vertices = []

    for i in range(N_THETA):
        t = 2*math.pi*i/N_THETA
        vertices.append((X1, R*math.cos(t), R*math.sin(t)))
    for i in range(N_THETA):
        t = 2*math.pi*i/N_THETA
        vertices.append((X2, R*math.cos(t), R*math.sin(t)))
    vertices.append((X1, 0.0, 0.0))
    vertices.append((X2, 0.0, 0.0))

    cap1 = 2*N_THETA + 1
    cap2 = 2*N_THETA + 2

    faces = []

    # Side wall - CCW from outside, outward radial normal
    for i in range(N_THETA):
        a = i + 1
        b = ((i + 1) % N_THETA) + 1
        c = N_THETA + ((i + 1) % N_THETA) + 1
        d = N_THETA + i + 1
        # Quad (a,b,c,d) viewed from outside is CCW -> outward normal
        faces.append((a, b, c))
        faces.append((a, c, d))

    # Cap at X1 - outward normal = -x
    # From outside (looking from -x toward +x), CCW means going CW in (y,z)
    # i.e. from p_{i+1} to p_i around the centre
    for i in range(N_THETA):
        b = ((i + 1) % N_THETA) + 1
        c = i + 1
        faces.append((cap1, b, c))

    # Cap at X2 - outward normal = +x
    # From outside (looking from +x toward -x), CCW means going CCW in (y,z)
    for i in range(N_THETA):
        b = N_THETA + i + 1
        c = N_THETA + ((i + 1) % N_THETA) + 1
        faces.append((cap2, b, c))

    return vertices, faces


def verify_closed(vertices, faces):
    """Every edge must appear in exactly two triangles (manifold + closed)."""
    edge_count = defaultdict(int)
    for (i, j, k) in faces:
        for (a, b) in ((i, j), (j, k), (k, i)):
            e = tuple(sorted((a, b)))
            edge_count[e] += 1

    bad = [(e, c) for e, c in edge_count.items() if c != 2]
    if bad:
        print(f"!! {len(bad)} edges not shared by exactly 2 triangles", file=sys.stderr)
        for e, c in bad[:5]:
            print(f"   edge {e}: {c}", file=sys.stderr)
        return False
    return True


def verify_outward(vertices, faces):
    """Triangle normals should match expected outward direction."""
    bad = 0
    for (i, j, k) in faces:
        v1 = vertices[i-1]
        v2 = vertices[j-1]
        v3 = vertices[k-1]
        u = (v2[0]-v1[0], v2[1]-v1[1], v2[2]-v1[2])
        v = (v3[0]-v1[0], v3[1]-v1[1], v3[2]-v1[2])
        nx = u[1]*v[2] - u[2]*v[1]
        ny = u[2]*v[0] - u[0]*v[2]
        nz = u[0]*v[1] - u[1]*v[0]
        cx = (v1[0]+v2[0]+v3[0])/3
        cy = (v1[1]+v2[1]+v3[1])/3
        cz = (v1[2]+v2[2]+v3[2])/3
        if abs(cx - X1) < 1e-3:
            ox, oy, oz = -1, 0, 0
        elif abs(cx - X2) < 1e-3:
            ox, oy, oz = 1, 0, 0
        else:
            mag = math.sqrt(cy*cy + cz*cz) or 1.0
            ox, oy, oz = 0, cy/mag, cz/mag
        if nx*ox + ny*oy + nz*oz < 0:
            bad += 1
    if bad:
        print(f"!! {bad} triangles have inward normals", file=sys.stderr)
        return False
    return True


def write_obj(vertices, faces, filename, region_name="amiCylinder"):
    with open(filename, "w") as f:
        f.write("# Wavefront OBJ file\n")
        f.write("# Regions:\n")
        f.write(f"#     0    {region_name}\n")
        f.write("#\n")
        f.write(f"# points    : {len(vertices)}\n")
        f.write(f"# triangles : {len(faces)}\n")
        f.write("#\n")
        for (x, y, z) in vertices:
            f.write(f"v {x:.6f} {y:.6f} {z:.6f}\n")
        f.write("\n")
        f.write(f"g {region_name}\n")
        for (i, j, k) in faces:
            f.write(f"f {i} {j} {k}\n")


def main():
    vertices, faces = generate()

    if not verify_closed(vertices, faces):
        sys.exit(1)
    if not verify_outward(vertices, faces):
        sys.exit(1)
    print(f"  ok Watertight: {len(vertices)} vertices, {len(faces)} triangles")
    print(f"  ok All triangles have outward normals")

    out_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                           "constant", "triSurface")
    os.makedirs(out_dir, exist_ok=True)
    out_file = os.path.join(out_dir, "amiCylinder.obj")
    write_obj(vertices, faces, out_file)
    print(f"  Wrote {out_file}")
    print(f"  Cylinder: R={R} m, x in [{X1},{X2}] m")


if __name__ == "__main__":
    main()
