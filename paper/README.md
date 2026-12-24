# Paper

`main.tex` is an IEEE conference paper about CodeJudge. Every number that depends on an experiment comes from
`generated/`, which `build_results.py` writes from the raw data in `data/`.

```bash
python paper/build_results.py       # data/ -> generated/ (standard library only)
cd paper && tectonic main.tex       # or: latexmk -pdf main.tex, or upload the folder to Overleaf
```

To update the Word version as well, run these commands from the project folder:

```bash
pip install python-docx pymupdf
(cd paper && tectonic --keep-intermediates main.tex)
python paper/build_docx.py
```

| Path | Content |
| --- | --- |
| `data/*.json.gz` | One file per experiment and repetition: machine, commit, and one row per submission |
| `data/before-fixes/` | First load and coordination runs, which revealed two defects that the paper mentions |
| `data/samples/` | Generated programs of each model with seed and settings, and the exact model version |
| `generated/` | Macros, table rows, and plot data; do not edit |
| `references.bib` | Bibliography |
| `main.pdf`, `main.docx` | The compiled paper, and a Word version that `build_docx.py` makes from the same source |

## Repeat the experiments

Run the **Experiments** workflow in GitHub Actions, or run `scripts/experiments.py` on an idle Linux host with the
full stack. Download the `result-*` artifacts, compress each JSON file with `gzip -9n` into `data/`, and run the two
commands above. The `models` input chooses between grading the archived samples (`committed`) and generating new ones.

Text that describes results is written by hand. After new data, read it again next to the new tables.
