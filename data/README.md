# Data Preparation

This directory contains a frozen snapshot of Mart Jürisoo's men's international football results and analysis-ready subsets for the eight teams in the report.

## Files

- `raw/results.csv`: unchanged upstream match-result snapshot.
- `raw/shootouts.csv`: unchanged upstream penalty-shootout snapshot.
- `raw/goalscorers.csv`: unchanged upstream goal-event snapshot used to screen extra-time goals.
- `raw/former_names.csv`: unchanged upstream team-name mapping snapshot.
- `processed/selected_team_matches.csv`: one row per eligible source match.
- `processed/selected_team_records.csv`: one row per target team per match, with `gf`, `ga`, and `venue_role` ready for modelling.
- `processed/selected_team_shootouts.csv`: relevant shootouts retained for the later extra-time review.
- `processed/data_manifest.json`: source version, checksum, filters, counts, and validation results.
- `processed/extra_time_review.csv`: all 20 reviewed candidates, including four direct-to-penalties matches that did not use extra time.
- `processed/extra_time_matches.csv`: the 16 verified extra-time matches and their 90-minute scores.
- `processed/selected_team_matches_90min.csv`: model-ready matches with verified extra-time results restored to their 90-minute scores.
- `processed/selected_team_records_90min.csv`: team-oriented version of the corrected match file.
- `processed/extra_time_manifest.json`: review counts, checksums, and validation results.

## Current Filter

The processed files include matches from **2022-06-11 through 2026-06-10**, inclusive, where at least one participant is Netherlands, Japan, Sweden, Tunisia, Portugal, Colombia, Uzbekistan, or Congo DR. The source name `DR Congo` is normalized to `Congo DR`.

The cutoff is enforced before the 2026 World Cup began. Consequently, no match dated 2026-06-11 or later—and therefore no match from this World Cup—is present in the processed files. The raw snapshot remains unchanged and does contain later matches; it must never be used directly for model fitting.

The base files retain the source's full-time values. Use the `*_90min.csv` files for modelling: 20 candidates were reviewed against official match reports, 16 were verified as reaching extra time, and six source scores were changed. Penalty shootouts alone are not treated as proof of extra time.

## Reproduce

From the repository root, run:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\prepare_data.ps1
powershell -NoProfile -ExecutionPolicy Bypass -File .\scripts\apply_90min_scores.ps1
```

The scripts fail on duplicate keys, negative scores, unmatched corrections, missing target teams, or any 2026 World Cup leakage.
