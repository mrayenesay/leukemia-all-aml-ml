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
python final/scripts/run_golub_cv.py --methods tabpfn     # bonus B2 (TabPFN v2), see below
python final/scripts/run_interpretability.py             # EN-LR gene weights per outer fold, overlap with Golub 1999
python final/scripts/run_loss_curves.py                  # training/validation loss of the bonus networks (seed 42)
python final/scripts/make_final_figures.py               # figures from final/results
python final/scripts/make_paper_tables.py               # LaTeX tables and numbers for final/paper/
```

The locked Golub runs (`--mode split`, `--mode all72`) need `--open-locked-test`; see the
Protocol section. Bonus methods given with `--methods` write to `<mode>_bonus/` (or
`<cohort>_bonus/`, `transfer_bonus/`) and keep the rows of the other bonus methods there.

## Paper

`final/paper/main.tex` (IEEE conference, 6 pages) and `final/paper/supplement.tex` read the
tables and numbers from `final/paper/generated/` and the figures from `final/results/figures/`.
Compile with `tectonic -X compile main.tex` (or `latexmk -pdf`) inside `final/paper/`.
The GenAI declaration (Appendix A) is `final/genai/main.tex`.

Extra dependencies (TPE search, TabPFN): `pip install -r final/requirements.txt`.
TabPFN (B2) runs with the v2 classifier weights, downloaded once (29 MB, from
the Hugging Face repository `Prior-Labs/TabPFN-v2-clf`, no account needed) to
`~/.cache/tabpfn/` or to the path in `TABPFN_V2_WEIGHTS`:

```bash
python -c "from pathlib import Path; from tabpfn.model_loading import download_model, ModelSource; from tabpfn.constants import ModelVersion; s = ModelSource.get_classifier_v2(); download_model(Path.home() / '.cache/tabpfn' / s.default_filename, version=ModelVersion.V2, which='classifier')"
```
The frozen choices and the locked-test plan are in [PROTOCOL.md](PROTOCOL.md).

## Layout

```
final/
  src/leukemia_final/
    models.py        pipelines; frozen and interim (registered) search spaces (DT, EN-LR, SVM, RF)
    evaluation.py    nested CV, metrics, corrected resampled t (Nadeau and Bengio, 2003), Holm
    preprocessing.py NaN-aware variance filter for MILE and Andersson
    transfer.py      cross-cohort data, representations, calibration, bootstrap, prevalence subsets
    bonus.py         bonus models: balanced MLP, autoencoder + LR (B1), TabPFN v2 (B2)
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
    run_interpretability.py   EN-LR coefficients per outer fold, gene overlap across cohorts
    run_loss_curves.py        loss per epoch of the MLP and the autoencoder
    make_final_figures.py     figures for the paper
    make_paper_tables.py      LaTeX tables and number macros for the paper and supplement
  paper/             IEEE paper, supplement, bibliography, generated tables
  genai/             GenAI declaration (Appendix A)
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
