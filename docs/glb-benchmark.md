# Reference-asset benchmark

Select Windows menu 6 → 6, enter a trusted local GLB 2 file. The read-only
metadata inspector reports unique geometry vs active-scene instanced
triangles, mesh counts, primitive/material counts, textures, skin/animation
counts, and UV/normal/vertex-color presence. It reads only a bounded JSON
chunk, checks GLB header/chunk sizes, and never follows external resource URIs.

A realistic game-car pipeline should judge silhouette from reference views,
actual panel seams and pivots, texture and material detail, wheel geometry,
and scene triangle count rather than optimizing polygon count alone.
A repeated asset (such as a shared wheel mesh) counts once in unique
geometry but once per visible mesh instance in the active scene.
Material primitives help estimate rendering work, but do not measure actual
engine draw calls. Metadata does not prove mesh validity, artist fidelity,
UV quality, license rights, or engine readiness. Import and independently
check geometry, dimensions, joints and rendered views in a trusted scratch
project before any production decision. Use only authorized assets and do
not redistribute references or their textures without permission.
