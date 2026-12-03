# Whole-spine vertebral numbering cases

The Spine Imaging lesson and the numbering rows in lumbar disc MRI, contrast lumbar MRI and lumbar CT open this reader. It compares the four cases published by Bernhard J. Tins and Birender Balain in 2016. Their study counted from C2 with a convention of seven cervical and twelve thoracic vertebrae. Figures 1 and 2 illustrate sacralised L5 and lumbarised S1. Figures 3 and 4 illustrate numerical variants with a conventional-looking lumbosacral junction. The latter two cases also have cervical fusion or block formation, so the relationship of the posterior elements is important during enumeration. [Publication and methods](https://doi.org/10.1007/s13244-016-0468-7).

Each case keeps its published sagittal view, the available companion views and a complete unmodified figure. A learner can place count markers on the sagittal image, inspect the authors’ complementary panels, then check a case-specific interpretation. Marks record the learner’s selections. They are local to the open reader and do not populate a patient report. The illustrations supply local anatomical context for numbering, without a source mask or independent patient-level registration.

The four delivered grayscale JPEGs are the compressed streams of PDF objects 16, 23, 37 and 36 in figure order. Each has more native pixels than the corresponding deposited web image. The original publication lettering and laterality marker are retained. The source comparison records the CC BY 4.0 grant, pinned source files, exact ten panel frames, grayscale hashes and corresponding web-panel correlations. [Original article](https://pmc.ncbi.nlm.nih.gov/articles/PMC4805617/) · [Licence](https://creativecommons.org/licenses/by/4.0/).

Download the JSON, XML, PDF and four numbered web figures listed in `source-comparison.json` into one directory. With the repository anatomy-source dependencies installed, run the following command to reproduce and check the delivered images.

```shell
python tools/anatomy_sources/package_vertebral_numbering.py /path/to/source-directory
```

Desktop and phone browser readbacks matched the original PDF grayscale samples across all ten isolated panels and all four complete figures. The verification also exercised all three clinical links, the lesson entry, keyboard and pointer counting, undo and clear, independent case answers, zoom, and recovery after rejection of a changed source image. [Browser comparison](browser-comparison.json).
