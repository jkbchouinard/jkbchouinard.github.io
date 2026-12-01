#!/usr/bin/env python3
"""Regenerates static/brain/points.bin. Not part of the site build.

  pip install numpy scipy scikit-image nibabel
  python tools/brain.py DIR static/brain/points.bin 24000

DIR holds mni_icbm152_{gm,wm}_tal_nlin_sym_09a_converted.nii.gz, from
https://github.com/nilearn/nilearn/tree/main/nilearn/datasets/data

Output: one row of 7 int8 per point (x y z, normal x y z, fold depth).
"""
import sys

import nibabel as nib
import numpy as np
from scipy import ndimage as nd
from skimage import measure
src, out, N = sys.argv[1], sys.argv[2], int(sys.argv[3])
g = nib.load(f"{src}/mni_icbm152_gm_tal_nlin_sym_09a_converted.nii.gz"); aff = g.affine
gm = g.get_fdata()/255; wm = nib.load(f"{src}/mni_icbm152_wm_tal_nlin_sym_09a_converted.nii.gz").get_fdata()/255
t = gm+wm
vol = nd.gaussian_filter(t, .6)
lab, n = nd.label(vol > .5); sizes = nd.sum(vol > .5, lab, range(1, n+1)); solid = lab == 1+np.argmax(sizes)
solid = nd.binary_fill_holes(solid)                             # fill enclosed cavities only
v = np.where(solid, np.maximum(vol, .51), np.minimum(vol, .49)); v = nd.gaussian_filter(v, .5)
V, F, _, _ = measure.marching_cubes(v, .5)
tri = V[F]; cr = np.cross(tri[:,1]-tri[:,0], tri[:,2]-tri[:,0]); area = np.linalg.norm(cr, axis=1)
rng = np.random.default_rng(0)
c = tri.mean(1)
# occlusion: fraction of tissue nearby (flat = .5, inside a fold -> 1, gyral crown -> less)
occ = nd.gaussian_filter(solid.astype(float), 3.0)
wide = nd.gaussian_filter(solid.astype(float), 6.0)
dep = .6*nd.map_coordinates(occ, c.T, order=1) + .4*nd.map_coordinates(wide, c.T, order=1)
dep = dep - np.median(dep)
# keep faces visible from some yaw (z-buffer at 1 mm)
W = c@aff[:3,:3].T + aff[:3,3]; W -= W.mean(0); vis = np.zeros(len(F), bool)
for a_ in np.radians(np.arange(0, 360, 10)):
    x = -W[:,1]*np.cos(a_)+W[:,0]*np.sin(a_); z_ = -W[:,0]*np.cos(a_)-W[:,1]*np.sin(a_)
    i = ((x+130)).astype(int)*300 + (W[:,2]+130).astype(int)
    Z = np.full(300*300, -1e9); np.maximum.at(Z, i, z_); vis |= z_ > Z[i]-1.5
p = area*vis; idx = rng.choice(len(F), N, replace=False, p=p/p.sum())
fld = nd.gaussian_filter(v, 2.0); gr = np.stack([nd.map_coordinates(a, c[idx].T, order=1) for a in np.gradient(fld)], 1)
nrm = -gr/np.maximum(np.linalg.norm(gr, axis=1, keepdims=True), 1e-9)
P = c[idx]@aff[:3,:3].T + aff[:3,3]; nrm = nrm*np.sign(np.diag(aff[:3,:3]))
lo, hi = P.min(0), P.max(0); P = P-(lo+hi)/2; scale = 127/np.abs(P).max(); P *= scale
dq = np.clip(dep[idx]/.16, -1, 1)*127
A = np.c_[P, nrm*127, dq].round().astype(np.int8)
A.tofile(out); print(len(A), 'pts', A.nbytes, 'bytes; extents mm', hi-lo, 'depth pct', np.percentile(dep[idx],[10,50,90]))
