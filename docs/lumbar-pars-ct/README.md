# Lumbar pars CT figures

The CT lumbar spine report opens two published cases at `/app/radiology/lumbar-pars-ct/index.html#bilateral` and `#pedicle`. The first comparison keeps the right parasagittal, left parasagittal and axial views paired by time point. The second case presents two CT panels and retains the two radiographs in the intact figure. Publication images lack the source DICOM series, physical pixel spacing and longitudinal registration.

The version 1 PMC Open Access JSON and article XML for each case identify CC BY 4.0. The reader credits the authors and links the papers and licence. The source receipts record the authors, captions, deposit URLs and hashes for the source PDF, XML, metadata and figure images. [Sasaji and colleagues](https://pmc.ncbi.nlm.nih.gov/articles/PMC5168473/) · [Takahashi and colleagues](https://pmc.ncbi.nlm.nih.gov/articles/PMC13110099/) · [Licence](https://creativecommons.org/licenses/by/4.0/).

Sasaji Figures 1 and 2 combine underlying CMYK image objects with PDF vector arrows and level and side labels. Rendering each entire figure at 288 dpi preserves those annotations and all three panel letters. The selected views change only the visible rectangle. Takahashi Figure 1 contains a single 2,892 × 3,279 RGB JPEG stream with the original coloured arrows. The delivered JPEG is byte-identical to PDF object 45 on page 3.

To reproduce, download the PDF, XML, JSON and reviewed web-figure JPEGs identified in `source-comparison.json` into the corresponding `PMC5168473.1` and `PMC13110099.1` directories under a temporary source directory. Set up the repository anatomy-check dependencies and Poppler, then run the following from the repository root.

```shell
python tools/anatomy_sources/package_lumbar_pars_ct.py /path/to/source-directory
```

This compares the delivered pixels and full longitudinal annotations with fresh renders and matches each of the ten PDF panels to the corresponding independently deposited web-panel image. The Pearson correlations compare grayscale images downsampled to the deposited web resolution. Source crop bounds, scores and decoded pixel hashes are in the receipt. The comparison checks source identity and panel ordering. It does not provide independent clinical approval.
