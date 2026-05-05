#!/usr/bin/env python3
"""
Generate validation plots for NREL 5MW mergeMeshes CFD case.

Reads:
  solution/postProcessing/forces/0/force_0.dat
  solution/postProcessing/forces/0/moment_0.dat
  log.pimpleFoam.flipped_final  (for AMI weight history)

Writes:
  plots/nrel5mw_transient.png/.pdf
  plots/nrel5mw_validation.png/.pdf
  plots/nrel5mw_ami_weights.png/.pdf
"""
import os
import re
import numpy as np
import matplotlib.pyplot as plt

OMEGA = -1.2671                # rad/s
NREL_FX_REF    = 700.0          # kN
NREL_MX_REF    = 4180.0         # kNm
NREL_POWER_REF = 5.30           # MW

CASE_DIR  = "."
FORCE_DAT  = os.path.join(CASE_DIR, "solution/postProcessing/forces/0/force_0.dat")
MOMENT_DAT = os.path.join(CASE_DIR, "solution/postProcessing/forces/0/moment_0.dat")
LOG_FILE   = os.path.join(CASE_DIR, "log.pimpleFoam.flipped_final")

PLOTS_DIR = os.path.join(CASE_DIR, "plots")
os.makedirs(PLOTS_DIR, exist_ok=True)


def read_force_file(path):
    data = []
    with open(path) as f:
        for line in f:
            line = line.strip()
            if not line or line.startswith('#'):
                continue
            parts = line.split()
            if len(parts) < 4:
                continue
            try:
                data.append([float(parts[0]), float(parts[1]), float(parts[2]), float(parts[3])])
            except ValueError:
                continue
    return np.array(data) if data else None


print("Reading force files…")
fdata = read_force_file(FORCE_DAT)
mdata = read_force_file(MOMENT_DAT)
if fdata is None or mdata is None:
    raise SystemExit("Could not read force files")

# Skip the first 5 timesteps - they contain numerical startup spikes
# that swamp the y-axis scaling.
SKIP = 5
fdata = fdata[SKIP:]
mdata = mdata[SKIP:]

t      = fdata[:, 0]
Fx_kN  = fdata[:, 1] / 1000.0
Mx_kNm = mdata[:, 1] / 1000.0
P_MW   = -mdata[:, 1] * OMEGA / 1e6
print(f"  Skipped first {SKIP} timesteps (startup transient spikes)")

print(f"  Read {len(t)} timesteps spanning t = {t[0]:.4f} to {t[-1]:.4f} s")

half = len(t) // 2
mean_Fx = float(np.mean(Fx_kN[half:]))
mean_Mx = float(np.mean(Mx_kNm[half:]))
mean_P  = float(np.mean(P_MW[half:]))

print(f"  Mean Fx = {mean_Fx:.1f} kN  ({mean_Fx/NREL_FX_REF*100:.1f}%)")
print(f"  Mean Mx = {mean_Mx:.1f} kNm ({mean_Mx/NREL_MX_REF*100:.1f}%)")
print(f"  Mean P  = {mean_P:.3f} MW  ({mean_P/NREL_POWER_REF*100:.1f}%)")

# Plot 1: transient
print("\nGenerating transient plot…")
fig, axes = plt.subplots(3, 1, figsize=(9, 8.5), sharex=True)
axes[0].plot(t, Fx_kN, '-', color='#1f77b4', linewidth=1.5, label='CFD (this work)')
axes[0].axhline(NREL_FX_REF, color='red', linestyle='--', linewidth=1.2, label=f'NREL ref ({NREL_FX_REF:.0f} kN)')
axes[0].set_ylabel('Thrust [kN]')
axes[0].grid(alpha=0.3); axes[0].legend(loc='lower right')
axes[0].set_title('NREL 5MW Sliding-Mesh CFD - Transient Forces (mergeMeshes, OpenFOAM v2512)')

axes[1].plot(t, Mx_kNm, '-', color='#2ca02c', linewidth=1.5, label='CFD (this work)')
axes[1].axhline(NREL_MX_REF, color='red', linestyle='--', linewidth=1.2, label=f'NREL ref ({NREL_MX_REF:.0f} kNm)')
axes[1].set_ylabel('Aerodynamic torque [kNm]')
axes[1].grid(alpha=0.3); axes[1].legend(loc='lower right')

axes[2].plot(t, P_MW, '-', color='#d62728', linewidth=1.5, label='CFD (this work)')
axes[2].axhline(NREL_POWER_REF, color='red', linestyle='--', linewidth=1.2, label=f'NREL rated ({NREL_POWER_REF:.2f} MW)')
axes[2].set_ylabel('Aerodynamic power [MW]')
axes[2].set_xlabel('Time [s]')
axes[2].grid(alpha=0.3); axes[2].legend(loc='lower right')

fig.text(0.99, 0.005,
    f'Time-averaged (t > {t[half]:.3f} s):  Fx = {mean_Fx:.1f} kN ({mean_Fx/NREL_FX_REF*100:.1f}%)  |  '
    f'Mx = {mean_Mx:.0f} kNm ({mean_Mx/NREL_MX_REF*100:.1f}%)  |  '
    f'P = {mean_P:.2f} MW ({mean_P/NREL_POWER_REF*100:.1f}%)',
    ha='right', fontsize=8, style='italic')

plt.tight_layout(rect=[0, 0.02, 1, 1])
plt.savefig(os.path.join(PLOTS_DIR, 'nrel5mw_transient.png'), dpi=300, bbox_inches='tight')
plt.savefig(os.path.join(PLOTS_DIR, 'nrel5mw_transient.pdf'),         bbox_inches='tight')
plt.close()
print(f"  Wrote {PLOTS_DIR}/nrel5mw_transient.png/.pdf")

# Plot 2: validation bar chart
print("\nGenerating validation bar chart…")
fig, ax = plt.subplots(figsize=(8.5, 5.5))
categories     = ['Thrust\n[kN]', 'Torque\n[kNm × 10]', 'Power\n[MW × 100]']
this_work_vals = [mean_Fx, mean_Mx / 10.0, mean_P * 100.0]
nrel_vals      = [NREL_FX_REF, NREL_MX_REF / 10.0, NREL_POWER_REF * 100.0]
x = np.arange(len(categories))
width = 0.35
ax.bar(x - width/2, this_work_vals, width, label='This work (mergeMeshes)', color='#1f77b4')
ax.bar(x + width/2, nrel_vals,      width, label='NREL/TP-500-38060',       color='#d62728')
for i in range(len(categories)):
    pct = this_work_vals[i] / nrel_vals[i] * 100
    ax.text(x[i] - width/2, this_work_vals[i] * 1.02, f'{this_work_vals[i]:.0f}\n({pct:.1f}%)',
            ha='center', va='bottom', fontsize=10, fontweight='bold')
    ax.text(x[i] + width/2, nrel_vals[i] * 1.02, f'{nrel_vals[i]:.0f}',
            ha='center', va='bottom', fontsize=10)
ax.set_ylabel('Magnitude (mixed units)')
ax.set_title('NREL 5MW Validation - CFD vs Reference')
ax.set_xticks(x); ax.set_xticklabels(categories)
ax.legend(); ax.grid(axis='y', alpha=0.3)
ax.set_ylim(0, max(max(this_work_vals), max(nrel_vals)) * 1.18)
plt.tight_layout()
plt.savefig(os.path.join(PLOTS_DIR, 'nrel5mw_validation.png'), dpi=300, bbox_inches='tight')
plt.savefig(os.path.join(PLOTS_DIR, 'nrel5mw_validation.pdf'),         bbox_inches='tight')
plt.close()
print(f"  Wrote {PLOTS_DIR}/nrel5mw_validation.png/.pdf")

# Plot 3: AMI weight history
print("\nGenerating AMI weight history plot…")
if os.path.exists(LOG_FILE):
    src_min, src_max, tgt_min, tgt_max = [], [], [], []
    with open(LOG_FILE) as f:
        for line in f:
            m = re.search(
                r'AMI: Patch (source|target) sum\(weights\) min:([\d.e+-]+) max:([\d.e+-]+)',
                line)
            if m:
                kind, mn, mx = m.group(1), float(m.group(2)), float(m.group(3))
                if kind == 'source':
                    src_min.append(mn); src_max.append(mx)
                else:
                    tgt_min.append(mn); tgt_max.append(mx)
    if src_min and tgt_min:
        n = min(len(src_min), len(tgt_min))
        idx = np.arange(n)
        fig, ax = plt.subplots(figsize=(9, 5))
        ax.plot(idx, src_min[:n], '-',  color='#1f77b4', linewidth=1.2, label='source min')
        ax.plot(idx, src_max[:n], '--', color='#1f77b4', linewidth=1.0, alpha=0.6, label='source max')
        ax.plot(idx, tgt_min[:n], '-',  color='#d62728', linewidth=1.2, label='target min')
        ax.plot(idx, tgt_max[:n], '--', color='#d62728', linewidth=1.0, alpha=0.6, label='target max')
        ax.axhline(1.0, color='black',  linestyle=':', linewidth=1.0, alpha=0.5, label='ideal')
        ax.axhline(0.5, color='orange', linestyle=':', linewidth=1.0, alpha=0.7, label='health threshold')
        ax.set_xlabel('AMI evaluation index (PIMPLE iterations × timesteps)')
        ax.set_ylabel('Sum of AMI weights')
        ax.set_title('AMI weight evolution - mergeMeshes architecture')
        ax.legend(loc='upper right', ncol=3, fontsize=9)
        ax.grid(alpha=0.3); ax.set_ylim(0, 2.0)
        plt.tight_layout()
        plt.savefig(os.path.join(PLOTS_DIR, 'nrel5mw_ami_weights.png'), dpi=300, bbox_inches='tight')
        plt.savefig(os.path.join(PLOTS_DIR, 'nrel5mw_ami_weights.pdf'),         bbox_inches='tight')
        plt.close()
        print(f"  Wrote {PLOTS_DIR}/nrel5mw_ami_weights.png/.pdf")
    else:
        print("  No AMI weight data found in log. Skipping.")
else:
    print(f"  Log file not found. Skipping AMI weights plot.")

print("\nAll plots generated successfully.")
