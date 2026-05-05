#!/usr/bin/env python3
"""Render the v3 NREL 5MW blade STL as a labeled multi-view image."""
import struct
import math
import numpy as np
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d import Axes3D  # noqa
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
import os
import sys

# First, generate the v3 STL
sys.path.insert(0, '/home/claude')
import importlib.util
spec = importlib.util.spec_from_file_location("v3", "/home/claude/make_blade_stl_v3.py")
v3 = importlib.util.module_from_spec(spec)

# Build blade triangles directly without writing
all_tris = []
for b in range(3):
    spec.loader.exec_module(v3) if b == 0 else None
    blade = v3.build_blade(blade_index=b)
    all_tris.extend(blade)

# Convert to numpy arrays
tris_np = np.array(all_tris)  # shape: (n_tri, 3, 3)
print(f"Total triangles: {len(tris_np)}")
print(f"Bounding box: x {tris_np[:,:,0].min():.1f}..{tris_np[:,:,0].max():.1f}  "
      f"y {tris_np[:,:,1].min():.1f}..{tris_np[:,:,1].max():.1f}  "
      f"z {tris_np[:,:,2].min():.1f}..{tris_np[:,:,2].max():.1f}")

# Color triangles by radial position (distance from rotor axis)
centroids = tris_np.mean(axis=1)
radii = np.sqrt(centroids[:,1]**2 + centroids[:,2]**2)

fig = plt.figure(figsize=(16, 10))

# ============================================================
# Panel 1: Isometric view of the full rotor
# ============================================================
ax1 = fig.add_subplot(2, 2, 1, projection='3d')
poly = Poly3DCollection(tris_np, alpha=0.85, edgecolor='none')
poly.set_array(radii)
poly.set_cmap('viridis')
ax1.add_collection3d(poly)

# Draw rotation axis
ax1.plot([-15, 15], [0, 0], [0, 0], 'r-', linewidth=2, alpha=0.7, label='rotor axis (+x = wind dir)')
# Wind direction arrow
ax1.quiver(-25, 0, 0, 8, 0, 0, color='blue', arrow_length_ratio=0.3, linewidth=2)
ax1.text(-22, 0, 8, 'wind\n11.4 m/s', color='blue', fontsize=9, ha='center')

ax1.set_xlim(-30, 30)
ax1.set_ylim(-70, 70)
ax1.set_zlim(-70, 70)
ax1.set_xlabel('x (wind, m)')
ax1.set_ylabel('y (m)')
ax1.set_zlabel('z (m)')
ax1.set_title('Isometric view — 3 blades, 120° apart\n(126 m diameter, R = 63 m)', fontsize=11)
ax1.view_init(elev=15, azim=-65)
ax1.set_box_aspect([1, 2, 2])

# ============================================================
# Panel 2: View from upwind (looking +x toward -x): see the rotor disk
# ============================================================
ax2 = fig.add_subplot(2, 2, 2, projection='3d')
poly2 = Poly3DCollection(tris_np, alpha=0.9, edgecolor='none')
poly2.set_array(radii)
poly2.set_cmap('viridis')
ax2.add_collection3d(poly2)

# Show direction of rotation
theta = np.linspace(0, 2*np.pi, 60)
arrow_r = 70
ax2.plot(np.zeros_like(theta), arrow_r*np.cos(theta), arrow_r*np.sin(theta),
         'k--', alpha=0.3, linewidth=1)
ax2.text(0, 0, -85, 'rotation: 12.1 RPM\n(viewed from upwind)', ha='center', fontsize=9)

ax2.set_xlim(-15, 15)
ax2.set_ylim(-75, 75)
ax2.set_zlim(-75, 75)
ax2.set_xlabel('x (wind, m)')
ax2.set_ylabel('y (m)')
ax2.set_zlabel('z (m)')
ax2.set_title('Front view (looking downwind)\n— shows the rotor disk', fontsize=11)
ax2.view_init(elev=0, azim=180)
ax2.set_box_aspect([1, 5, 5])

# ============================================================
# Panel 3: Side view of one blade (showing twist + chord profile)
# ============================================================
ax3 = fig.add_subplot(2, 2, 3, projection='3d')
# Show only the first blade
n_per_blade = len(tris_np) // 3
blade1 = tris_np[:n_per_blade]
poly3 = Poly3DCollection(blade1, alpha=0.9, edgecolor='black', linewidth=0.05)
b_centroids = blade1.mean(axis=1)
b_radii = np.sqrt(b_centroids[:,1]**2 + b_centroids[:,2]**2)
poly3.set_array(b_radii)
poly3.set_cmap('viridis')
ax3.add_collection3d(poly3)

ax3.set_xlim(-5, 5)
ax3.set_ylim(-8, 8)
ax3.set_zlim(0, 70)
ax3.set_xlabel('x (wind, m)')
ax3.set_ylabel('y (m)')
ax3.set_zlabel('z (radial, m)')
ax3.set_title('Single blade — side view\n(see the twist: 13° at root → 0° at tip)', fontsize=11)
ax3.view_init(elev=8, azim=-85)
ax3.set_box_aspect([1, 2, 6])

# ============================================================
# Panel 4: Cross-sections at several radii (the airfoil progression)
# ============================================================
ax4 = fig.add_subplot(2, 2, 4)

# Generate sections at specific radii to show the airfoil progression
section_radii = [4.0, 11.75, 19.95, 28.15, 36.35, 44.55, 56.16, 62.0]
colors = plt.cm.viridis(np.linspace(0.05, 0.95, len(section_radii)))

for r, color in zip(section_radii, colors):
    twist_deg, chord, airfoil = v3.interpolate_blade(r)
    sec = v3.get_section(airfoil, chord, n_pts=80)
    cs = math.cos(math.radians(twist_deg))
    sn = math.sin(math.radians(twist_deg))
    xs, ys = [], []
    for chord_c, thick_c in sec:
        x_loc = thick_c * cs + chord_c * sn
        y_loc = -thick_c * sn + chord_c * cs
        xs.append(x_loc)
        ys.append(y_loc)
    xs.append(xs[0]); ys.append(ys[0])  # close
    ax4.plot(ys, xs, '-', color=color, linewidth=1.8,
             label=f'r={r:.1f}m  {airfoil}, c={chord:.1f}m, β={twist_deg:.1f}°')
    # Mark pitch axis
    ax4.plot([0], [0], 'k+', markersize=4)

ax4.set_aspect('equal')
ax4.set_xlabel('y (chord, tangential to rotation) [m]')
ax4.set_ylabel('x (thickness, along wind) [m]')
ax4.set_title('Airfoil sections along the span\n(viewed from blade tip looking inward)', fontsize=11)
ax4.legend(loc='upper left', fontsize=7, framealpha=0.9, ncol=1)
ax4.grid(alpha=0.3)
ax4.axhline(0, color='k', linewidth=0.3, alpha=0.5)
ax4.axvline(0, color='k', linewidth=0.3, alpha=0.5)

# Overall title
fig.suptitle('NREL 5MW Reference Wind Turbine — Blade Geometry (v3)\n'
             'Generated from Jonkman et al. (2009) NREL/TP-500-38060',
             fontsize=13, fontweight='bold', y=1.0)

plt.tight_layout()
plt.savefig('/mnt/user-data/outputs/nrel5mw_blade_geometry.png', dpi=150, bbox_inches='tight')
plt.savefig('/mnt/user-data/outputs/nrel5mw_blade_geometry.pdf', bbox_inches='tight')
print("Saved: nrel5mw_blade_geometry.png/.pdf")
