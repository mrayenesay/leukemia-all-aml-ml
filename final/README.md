# Final phase: models, nested CV and bonuses

Everything for the final report lives in this folder. The interim submission
(tag `ara-rapor-teslim`) is left as it was: this code only *imports* the interim
package `src/leukemia` (data loaders, preprocessing, seeds) and writes its outputs
to `final/results/`.

## Run

From the repository root, after `python scripts/download_data.py`:

```bash
python final/scripts/run_golub_cv.py                     # nested CV on the 38 Golub training samples
python final/scripts/run_golub_cv.py --methods enlr svm  # a subset of methods
python final/scripts/run_leakage.py                      # leakage demonstration (200 permutations)
python final/scripts/run_search_comparison.py            # grid vs random vs TPE
python final/scripts/run_ablation.py                     # k curve, preprocessing, sensitivity
python final/scripts/run_cohort_cv.py --cohort andersson # nested CV within Andersson (5x5)
python final/scripts/run_cohort_cv.py --cohort mile --repeats 1  # within MILE (1x5)
python final/scripts/run_cohort_cv.py --cohort andersson --imputer knn --methods enlr svm --cache
                                                         # k-NN imputation ablation
python final/scripts/run_transfer.py                     # transfer between cohorts (6 directions)
python final/scripts/run_golub_cv.py --methods mlp ae     # bonus B1 (MLP, autoencoder) -> dev38_bonus/
python final/scripts/make_final_figures.py               # figures from final/results
```

Extra dependency for the TPE search: `pip install -r final/requirements.txt`.
The frozen choices and the locked-test plan are in [PROTOCOL.md](PROTOCOL.md).

## Layout

```
final/
  src/leukemia_final/
    models.py        pipelines; frozen and interim (registered) search spaces (DT, EN-LR, SVM, RF)
    evaluation.py    nested CV, metrics, corrected resampled t (Nadeau and Bengio, 2003), Holm
    preprocessing.py NaN-aware variance filter for MILE and Andersson
    transfer.py      cross-cohort data, representations, calibration, bootstrap, prevalence subsets
    bonus.py         bonus models: balanced MLP, autoencoder + logistic regression (B1)
    search.py        random and Optuna TPE versions of the searches
    lock.py          access to the 34 locked Golub samples (logged)
    paths.py         output folders under final/results/
  scripts/
    run_golub_cv.py           Golub: dev38 / all72 nested CV and the fixed 38/34 split
    run_cohort_cv.py          MILE and Andersson: within-cohort nested CV
    run_transfer.py           transfer between cohorts: fixed / cohort z-score / rank
    run_leakage.py            proper vs leaky protocols, real and permuted labels
    run_search_comparison.py  grid vs random vs TPE inner search
    run_ablation.py           k curve, preprocessing variants, hyperparameter sensitivity
    make_final_figures.py     figures for the paper
  PROTOCOL.md        decisions frozen before the locked test data are opened
  results/           generated outputs
```

## Protocol

- Every data-dependent step (fold-change filter, imputation, scaling, gene
  selection) is a `Pipeline` stage, refitted on each inner and outer training fold.
- Outer loop: stratified 5-fold CV with seeds 42, 7, 123, 2024, 31337; all methods
  share the same outer folds. Inner loop: stratified 5-fold search on the outer
  training fold, scored by balanced accuracy.
- Positive class: AML. Metrics: accuracy, balanced accuracy, precision, recall
  (sensitivity), specificity, F1, ROC-AUC and the confusion matrix.
- **Locked test data.** The 34 independent Golub samples are used only by
  `--mode all72` and `--mode split`, which run only with `--open-locked-test` and
  are logged in `final/results/locked_test_log.json`. They are run once, after the
  protocol is frozen; the pipeline is developed on `--mode dev38`.
