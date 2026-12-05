# True and false lumens on aortic CTA

The Acute Aortic Syndrome lesson and four reporting rows open Graz case 17. One acquisition supplies the unmarked CTA, channel outlines, axial/coronal/sagittal label maps and both rotatable surfaces. A cutaway places the matching CTA plane through the surfaces. The area chart lets readers navigate to a labelled voxel at a chosen axial level. [Original dataset](https://doi.org/10.6084/m9.figshare.22269091.v1) · [Methods and cohort](https://doi.org/10.1038/s41597-024-03284-2)

The graph sums labelled area in each original axial section. Multiple crossings can contribute to one section near the arch. The values depend on the orientation of the plane relative to the vessel. The dataset does not provide a segmented entry tear, flap, outer wall, ostial attribution or perfusion outcome.

| Source annotation | Voxels | Mask volume | Volume in Table 2 | Native surface triangles |
| --- | ---: | ---: | ---: | ---: |
| True lumen | 356,048 | 255.31 mL | 254.1 mL | 202,870 |
| False lumen | 496,428 | 355.97 mL | 358.2 mL | 179,764 |

The source files and acquisition are pinned in the [original source review](../graz-cta17-native-source-review.md). With the repository’s anatomy-source dependencies installed, run `python tools/anatomy_sources/package_graz_lumen_study.py /path/to/cta17.nrrd` using the original `raw CTs/cta17.nrrd` member. Its SHA-256 is `1c075da3d83ef18f8539dfc8d7df0895800fb8281946c10593cefbdd94895791`. Both native annotation files and reviewed RAS surfaces are in the source-review directory. The runtime preserves the native sample grid. Surface coordinates are translated into local millimetres for GPU display and retain their patient-space transform.

The independent source comparison used SimpleITK. The complete scan, both masks, all 920 axial counts, six initial planes and all source triangle indices matched. Browser checks compared the three planes, the physical location of the textured cut, the graph and the referring report links at mobile and desktop widths. [Source comparison](source-comparison.json) · [Browser comparison](browser-comparison.json)

## Double-oblique measurement

The thoracic aorta measurement report opens a reformat perpendicular to the direction chosen with two native CTA landmarks. Readers can place calipers with a pointer or keyboard and locate a measured point on the three original planes. A 3D cut uses the same patient-space plane, sampled CTA texture and selected source masks. The example landmarks demonstrate how to construct a local axis. An appropriate measurement level, local vessel direction and inner- or outer-edge convention require review of the source images. [ACC/AHA imaging and measurement guidance](https://pmc.ncbi.nlm.nih.gov/articles/PMC9876736/)

The output grid has 0.5 mm sample spacing. CT values use trilinear interpolation. Labels use nearest-neighbour sampling. The area readout counts only labelled samples inside the displayed field. An edge warning appears if a channel reaches the field boundary. Reproduce the reference planes with `python tools/anatomy_sources/verify_graz_oblique.py /path/to/cta17.nrrd`. [Original-source test planes](oblique-source-planes.json)
