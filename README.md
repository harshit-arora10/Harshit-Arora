Harshit Arora
Email: harshit.arora@mitwpu.edu.in
Video: (https://drive.google.com/file/d/1y01f1H8-wX3AaabbH81jmglnKfSm9m8j/view?usp=drive_link)

Run: python checker.py "<dataset_folder_path>"

# Ridgeline Network Health Checker

A command-line screening tool for the Ridgeline station dataset. It checks station time-series data and GPS logs for data-quality issues and writes `flags.csv` to the current working directory.

## Run

From this project directory, run:

```bash
python checker.py "<dataset_folder_path>"
```

On Windows PowerShell, for the provided pack:

```powershell
python checker.py "C:\Users\harsh\Downloads\ridgeline_data_pack (2)"
```

The checker does not modify the input dataset. It writes `flags.csv` in the directory from which the command is run.

## Project files

- `checker.py` — automated data-quality screening.
- `flags.csv` — screening results for the provided dataset pack.
- `report.html` — coordinator-facing network health report.
- `DECISIONS.md` — decision rationale, uncertainty, limitations, and hand calculation.
- `ai_logs/` — AI conversation logs documenting assistance used during the assignment.

## Notes and limitations

The screening rules include heuristic thresholds and event-specific checks based on the provided maintenance log. Some findings are provisional and should be confirmed in the field. The checker is intended as an initial screening aid, not an automatic ground-truth diagnosis. Do not place the dataset pack in this repository.
