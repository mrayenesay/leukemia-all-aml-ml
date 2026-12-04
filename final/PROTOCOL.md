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

## MILE and Andersson (added 2026-12-03, before any model was fitted on them)

Within-cohort nested CV (`run_cohort_cv.py`) with the same methods, frozen
grids, metrics and outer-fold seeds as Golub. Neither cohort has a locked part;
the locked external sets are MILE stage 2 (GSE13164) and TARGET, which are used
only to test models trained elsewhere.

- **Preprocessing.** Both cohorts are already on a log scale, so the Golub
  clip / fold-change / log2 steps do not apply. Instead the 5,000 most variable
  features of each training fold are kept (label-free, NaN-aware: MILE has 45
  probe sets empty in every array, which are never kept), then the remaining
  gaps are imputed with the training-fold median, z-scored, and SelectKBest
  picks k as on Golub. "all" therefore means these 5,000 features (Golub keeps
  about 3,300 after its filter). Reason: cost. Without the filter one EN-LR fit
  on all 21,370 Andersson features takes 2–4 min, which makes the frozen grid
  infeasible; with it, about 40 s at the largest k.
- **Outer repetitions.** Andersson (121 samples, 23 AML): 5 seeds × 5 folds,
  as on Golub. MILE (1,292 samples, 542 AML): 1 seed × 5 folds, i.e. about
  258 test samples per fold. The larger test folds give a small standard
  error, and five repetitions would take days of computing.
- **Imputation.** Median imputation is the primary choice; k-NN imputation
  (k = 5) is compared on Andersson as an ablation, as planned in the interim
  report.

## Not yet frozen

- Transfer between cohorts (week 4) and the locked external sets GSE13164
  and TARGET (week 6).
- Bonus models (MLP/autoencoder, TabPFN) get their own entry here before they
  are evaluated.

## Locked Golub runs (done 2026-12-03)

Both runs were made once, as listed above, with no change to code or grids in
between (`results/locked_test_log.json`).

| Method | 38/34 split: BA / AUC (errors of 34) | all72 nested CV: BA / AUC |
|---|---|---|
| DT | 0.914 / 0.914 (3) | 0.875 / 0.878 |
| EN-LR | 0.964 / 0.996 (1) | 0.963 / 0.995 |
| SVM | 0.964 / 0.996 (1) | 0.969 / 0.995 |
| RF | 0.939 / 0.993 (2) | 0.969 / 1.000 |

## Andersson within-cohort results (2026-12-04)

`results/cohort_cv/andersson/`, 5 seeds × 5 folds, median imputation:

| Method | BA [95% CI] | AUC | Recall (AML) | Specificity |
|---|---|---|---|---|
| DT | 0.867 [0.79–0.94] | 0.869 | 0.784 | 0.949 |
| EN-LR | 0.982 [0.94–1.00] | 1.000 | 0.984 | 0.980 |
| SVM | 0.977 [0.93–1.00] | 0.999 | 0.976 | 0.978 |
| RF | 0.953 [0.86–1.00] | 0.999 | 0.914 | 0.992 |

DT is worse than EN-LR (Holm p = 0.003) and SVM (p = 0.02); no other pair
differs. RF ranks AML correctly (AUC 0.999) but misses AML more often at the
default 0.5 threshold. Repeated errors fall on two ETV6/RUNX1 B-ALL samples
(GSM172793, GSM172776) and one T-ALL (GSM172749).

k-NN imputation (k = 5, `results/cohort_cv/andersson_knn/`, same folds) does
not help: EN-LR 0.969 vs 0.982 with the median (corrected paired t, p = 0.46),
SVM 0.973 vs 0.977 (p = 0.88); AUC 0.998–0.999 either way. The median stays
the primary choice. (The run used `--cache`; once, two workers read the same
cache file at the same moment and joblib recomputed that step, which does not
change the result.)

## MILE within-cohort results (2026-12-04)

`results/cohort_cv/mile/`, 1 seed × 5 folds (about 258 test samples per fold):

| Method | BA [95% CI] | AUC |
|---|---|---|
| DT | 0.967 [0.93–1.00] | 0.972 |
| EN-LR | 0.985 [0.98–0.99] | 0.998 |
| SVM | 0.985 [0.97–1.00] | 0.999 |
| RF | 0.980 [0.96–1.00] | 0.997 |

No pairwise difference is significant (Holm p = 1; with five folds the test
has little power). Errors concentrate in a few subtypes: mature B-ALL with
t(8;14) (2–4 of 13 missed by every method), T-ALL (4–10 of 174) and AML with
normal karyotype (7–14 of 351); t(12;21), t(1;19), t(15;17), t(8;21) and
inv(16) are never missed. Eight samples are missed by all four methods.

## Changes after freezing

None yet.
