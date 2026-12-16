## Rotterdam clean-air dashboard

From the repository root with your Python environment active, run:

```bash
python -m pip install -r dashboard/requirements.txt
python -m streamlit run dashboard/app.py
```

The app reads the current CSVs in `results/` after `bash run.sh`. A fresh checkout displays the pinned CSVs in `expected/` until all dashboard inputs are generated. The residential map needs the generated grid. The dashboard runs locally and the GitHub repository remains private.
