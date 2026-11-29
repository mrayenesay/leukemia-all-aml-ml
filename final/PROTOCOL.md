# Frozen protocol for the final study

Frozen on 2026-11-21, before the 34 locked Golub test samples are opened.
Every decision below was made from the 38 Golub training samples only
(`--mode dev38`). Any later change to this file has to be listed under
*Changes after freezing* with its date and reason.

## What was decided from the development runs

| Question | Evidence (dev38, 5 seeds × 5 outer folds) | Decision |
|---|---|---|
| Validation protocol | Leakage study (`run_leakage.py`, 200 label permutations): the nested protocol falls to chance on permuted labels (BA 0.51). Selecting genes outside the CV gives 0.79 and doing both shortcuts gives 0.84, on labels that carry no signal. | Nested CV with every data-dependent step inside the `Pipeline`. |
| Search method | `run_search_comparison.py`: grid, random (30) and TPE (30) are within 0.03 BA of each other for every model; the corrected CIs are about ±0.1 wide. Random and TPE are not more accurate; the full RF grid takes 22 min against 6.5 min for random search. | Grid search for DT, EN-LR and SVM (small spaces, exactly reproducible). Random search with 20 draws for RF, as registered. |
| Number of genes k | `run_ablation.py --parts kcurve`: SVM BA rises from 0.88 (k=5) to 0.97 (k=100–1000) and 1.00 (k=2000 and all genes, 25/25 folds). The all-gene SVM falls to BA 0.49 on 10 label permutations, so the 1.00 is not a leak. The registered grid stopped at k=500. | k grid widened to 10, 20, 50, 100, 200, 500, 1000, 2000, all. The inner CV still chooses k. |
| SVM C | The linear SVM chose C=0.001, the lower edge of the registered grid, in 24/25 folds. A direct check shows C below 0.001 is worse (CV BA 0.955 at 1e-4, 0.635 at 1e-5 with all genes). | C grid widened to 1e-5 … 1e3, so the chosen value is no longer on the edge. |
| EN-LR l1 ratio | Sensitivity grid: the best candidates have l1 ratio 0.1, the lowest registered value. | l1 ratio grid widened to 0, 0.1, 0.5, 0.9, 1 (0 is the ridge limit). |
| Preprocessing | `--parts preprocessing`: no filter, variance top 2000, min-max or no scaling all stay within 0.03 BA of the default; PCA is worse (EN-LR 0.885, SVM 0.903). | Default pipeline unchanged: clip, fold-change filter, log2, median imputation, z-scoring, SelectKBest(F). |

The grids are in `src/leukemia_final/models.py` (`METHODS`). The registered
interim grids are kept there as `INTERIM_SPACES`; the leakage study and the
search comparison were run on them and are reported as such. The nested CV and
ablation results from the interim grids are kept in
`results/*/dev38_interim_grid/`.

## Development results under the frozen grids

Nested CV on dev38 (`results/golub_cv/dev38/`), balanced accuracy / ROC-AUC,
with the interim-grid result in brackets:

| Method | Frozen grids | Interim grids |
|---|---|---|
| DT | 0.858 / 0.858 | (0.858 / 0.858) |
| EN-LR | 0.937 / 0.989 | (0.933 / 0.989) |
| SVM | 0.953 / 1.000 | (0.943 / 0.996) |
| RF | 0.916 / 0.981 | (0.916 / 0.989) |

No pairwise difference is significant (corrected resampled t, Holm p = 1).
What the inner searches chose:

- SVM: linear kernel in 25/25 folds; C = 0.001 (12), 0.0001 (10), 0.01 (3);
  k mostly 1000 (10/25), never "all". On 30 training samples many k values
  tie at inner BA 1, and the tie goes to the smaller k.
- EN-LR: l1 ratio 0 with C = 0.001 in 17/25 folds, i.e. a strongly
  regularised ridge model; the sparse settings are rarely chosen.
- In the k curve the all-gene SVM now scores 0.986 instead of 1.000: the new
  C = 0.0001 ties with 0.001 in the inner CV, wins the tie (it is listed
  first) and makes three outer folds slightly worse.

These are reported as they are. The grids are **not** changed again because
of them: a further round of changes would be tuning on the 38 samples.

## Tie-breaking

`GridSearchCV` keeps the first of equally scored candidates. Grids are listed
from strong to weak regularisation (small C, small l1 ratio and few genes
first, "all" last), so a tie goes to the simpler model.

## Locked test data: what is run, once

After this file is committed, and only then:

1. `python final/scripts/run_golub_cv.py --mode split --open-locked-test`
   tune on the 38, test once on the 34 (guide 6.3a).
2. `python final/scripts/run_golub_cv.py --mode all72 --open-locked-test`
   nested CV on all 72 (guide 6.3b).

All four methods, the frozen grids above, no change between the two runs.
Each run is logged in `results/locked_test_log.json`. Balanced accuracy is
the primary metric and ROC-AUC the secondary one; the others are reported
alongside. Whatever the 34 samples show, the protocol is not tuned on them
afterwards. A known risk: the 34 test samples come partly from peripheral
blood and from other centres, so the model may do worse on them than in the
38-sample CV. That outcome is reported as it is.

## Not yet frozen

- MILE (GSE13159) and Andersson (GSE7186): their preprocessing (log scale,
  imputation choice) is decided in week 3 on their own training data. k values
  larger than the genes left after filtering are dropped from the grid for that
  cohort, decided before any of its test results are seen.
- Bonus models (MLP/autoencoder, TabPFN) get their own entry here before they
  are evaluated.

## Changes after freezing

None yet.
