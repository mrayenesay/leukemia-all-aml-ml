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

## Transfer between cohorts (added 2026-12-04, before any transfer model was fitted)

`run_transfer.py`. Answers K3 (fixed transfer vs label-free adaptation vs
within-sample rank) and K4 (how much of the threshold shift comes from the
target's class mix) of the interim plan. The interim pilot (one fixed
logistic regression, 100 genes, Golub 38) only motivated this design; its
numbers are not reused.

- **Cohorts and directions.** Golub (all 72; its locked phase is finished and
  no Golub model is chosen from this study), MILE (1,292) and Andersson (121):
  all six train → test directions. The locked external sets (GSE13164,
  TARGET) are not touched here (week 6).
- **Features.** Probes collapsed to gene symbols (the probe with the highest
  mean per gene, ambiguous probes dropped), Golub clipped and log2-transformed
  first, then the genes common to all three cohorts.
- **Representations** (each applied to the source and the target alike):
  1. *fixed*: values as they are; imputation and z-scoring use source
     statistics only, so a single new sample can be scored.
  2. *cohort z-score*: every cohort is standardised gene-wise with its own
     mean and SD. Label-free, but transductive: it needs the whole target set,
     and its statistics depend on the target's class mix.
  3. *rank*: within-sample percentile rank over the common genes; needs no
     cohort statistics.
  ComBat is not added as a fourth arm: without a class covariate it is a
  shrunken version of the cohort z-score, and with one it needs target labels.
- **Models.** The four methods with the frozen grids, tuned by the registered
  inner 5-fold search (seed 42) on the whole source cohort, then applied once
  to the target. Missing values are imputed with the source median; k = "all"
  means all common genes. The decision threshold is the model's default (0.5
  probability, or 0 for the SVM decision function) and is never tuned on the
  target.
- **Endpoints on the target.** Balanced accuracy (primary) and ROC-AUC with 95%
  bootstrap CIs (2,000 resamples of the target samples), plus the other
  metrics. For EN-LR and RF (which give probabilities): calibration intercept
  and slope, O/E (observed over mean predicted AML rate) and the Brier score.
  Representations are compared within a direction with a paired bootstrap of
  the balanced-accuracy difference. Error rates are split into T-ALL and
  B-lineage ALL where the target has lineage data (MILE, Andersson).
- **Prevalence experiment (K4).** For each direction and representation the
  trained model is applied to random subsets of the target with a fixed size
  and AML share π ∈ {0.1, 0.2, 0.3, 0.4, 0.5, 0.6}, 200 subsets each (size:
  the largest n for which every π can be drawn without replacement, at most
  300). For the cohort z-score the target statistics are recomputed on each
  subset. Balanced accuracy is insensitive to prevalence for a fixed scoring
  rule, so a trend with π under the z-score but not under the fixed or rank
  representation is the class-mix effect; what remains at the source's own π
  is attributed to the platform.

## Transfer results (2026-12-04)

`results/transfer/`, run once as registered (4 h 19 min). 3,469 common genes.
Balanced accuracy of EN-LR / RF (the other methods in `metrics.csv`):

| Direction | fixed | cohort z-score | rank |
|---|---|---|---|
| Golub → MILE | 0.500 / 0.500 | 0.942 / 0.939 | 0.897 / 0.907 |
| Golub → Andersson | 0.500 / 0.500 | 0.954 / 0.969 | 0.781 / 0.934 |
| MILE → Golub | 0.500 / 0.500 | 0.979 / 1.000 | 0.745 / 0.920 |
| MILE → Andersson | 0.969 / 0.837 | 0.974 / 0.963 | 0.959 / 0.990 |
| Andersson → Golub | 0.500 / 0.500 | 0.620 / 0.600 | 0.500 / 0.500 |
| Andersson → MILE | 0.500 / 0.500 | 0.782 / 0.744 | 0.500 / 0.500 |

What the run shows (descriptive; the paired bootstrap tests are in
`representation_tests.csv`, Holm-adjusted over all 72 comparisons):

- **Fixed transfer fails in 5 of 6 directions**: one class is predicted for
  every sample. For the linear models the ranking survives (AUC 0.97–1.00 at
  BA 0.50, the AUC/threshold split); the tree models lose the ranking as well
  (AUC 0.50, one Golub → Andersson RF 0.34), because their split points are
  absolute values that the target never crosses.
- **Cohort z-score** is better than fixed in all 18 significant comparisons and
  rescues every direction between Golub and MILE (0.91–1.00 for EN-LR, SVM,
  RF). From Andersson it stays low (0.56–0.80) although AUC is 0.97–0.99
  for EN-LR, SVM and RF.
  The source models for fixed and z-score are the same model (the pipeline
  z-scores the source anyway); only the target statistics differ.
- **Rank** helps RF but not the SVM (RBF or linear on ranks: BA 0.50 in every
  direction) and fails completely from Andersson. Within-sample gene order is
  not shared between platforms: the per-gene mean rank correlates 0.54
  (Golub–MILE), 0.37 (MILE–Andersson) and 0.24 (Golub–Andersson), while the
  ALL/AML differences correlate 0.45–0.67. Andersson measures log ratios
  against a reference, so its within-sample order is a different quantity.
- **Prevalence (K4).** Under fixed and rank the balanced accuracy is flat in
  the target's AML share π, as it must be. Under the z-score it is not:
  Andersson → Golub EN-LR falls from 0.90 (π = 0.1) to 0.51 (π = 0.6), and
  Andersson → MILE from 0.96 to 0.64; the share of samples called AML stays
  at 0.02–0.25 whatever π is (EN-LR). Andersson has π = 0.19, so its z-scored model
  carries that class mix into the target. From Golub (π = 0.35) and MILE
  (π = 0.42) the z-score curves peak at π = 0.3–0.5, near the source's own
  share. The failure from Andersson is
  therefore mostly the class mix, not the platform: at π = 0.1–0.2 the same
  EN-LR and RF models reach 0.70–0.96.
- **Calibration** is poor everywhere outside the z-score between Golub and
  MILE (EN-LR intercept 0.11 and −0.86, slope 0.63 and 1.51, O/E 1.01 and
  0.92). Fixed transfer gives intercepts around −14 for EN-LR (probabilities
  pushed to 0 or 1).
- **Lineage.** Where transfer works, T-ALL is called AML 2–5 times more often
  than B-lineage ALL (e.g. Golub → MILE z-score EN-LR 9.8% vs 2.8%; MILE →
  Andersson 18% vs 3%, 11 T-ALL).

## Bonus models B1 and B2 (added 2026-12-04, before any bonus model was fitted)

Same front of the pipeline as the four main methods (cohort steps, median
imputation, z-scoring on the training fold), the same outer folds and seeds,
the same inner 5-fold search scored by balanced accuracy, AML positive.
Each bonus model is compared with EN-LR and SVM on the shared outer folds
(corrected resampled t, Holm over the bonus comparisons only, so the main
results do not change).

- **B1a, MLP.** `MLPClassifier` (ReLU, Adam, learning rate 1e-3, at most 2000
  epochs, no early stopping: a validation split of 30 samples is too small),
  trained with balanced sample weights, on the SelectKBest genes. Random
  search with 20 draws over hidden layers (64), (256), (256, 64); L2 penalty
  alpha 1e-4, 1e-2, 1, 10; and the frozen k grid.
- **B1b, autoencoder + logistic regression.** A PyTorch autoencoder fitted on
  the training fold's expression values only (no labels): input → 256 → d →
  256 → input, ReLU, mean squared error, Adam (learning rate 1e-3, weight
  decay 1e-4), 300 full-batch epochs, fixed seed, one thread per worker. Its
  d-dimensional code goes to an L2 logistic regression with balanced class
  weights. It replaces SelectKBest (the code is the feature reduction). Grid
  search over d 8, 32 and C 0.01, 1, 100 (6 candidates).
- **B2, TabPFN.** A pretrained tabular foundation model used as it is: no
  fine-tuning and no search over its own settings. The inner search chooses
  only k from 50, 100, 200, 500, because the model takes at most 500 features.
  The package version, the weights and the device are written here when it is
  installed, before the first fit. *Filled in on 2026-12-14, after install
  and before any fit on our data:* `tabpfn` 10.4.0 with the TabPFN v2
  classifier weights (Hollmann et al., Nature 2025), the package's own v2
  default file `tabpfn-v2-classifier-finetuned-zk73skhh.ckpt` from the
  Hugging Face repository `Prior-Labs/TabPFN-v2-clf` (29,009,539 bytes,
  SHA-256 `cf8c519c…5210e49`; Prior Labs License 1.1, Apache-2.0 with an
  attribution clause), loaded from a local path. CPU (`device="cpu"`); the
  package's 1,000-sample CPU limit is lifted with
  `TABPFN_ALLOW_CPU_LARGE_DATASET=true` because MILE training folds have
  about 1,030 samples. Settings: package defaults (`n_estimators="auto"`,
  which resolved to 8 in the install test) except `balance_probabilities=True`,
  the counterpart of `class_weight="balanced"` in every other model, and
  `random_state=42`. The install test used random numbers only.

Order of runs, each once: Golub dev38; then Golub split and all72 (logged in
`results/locked_test_log.json`; the 34 samples were already opened for the
main methods on 2026-12-03, which the paper says); Andersson 5×5 and MILE
1×5; transfer with the cohort z-score only (the representation that works).
Nothing in this entry is changed after the dev38 run. Whether a bonus model
joins the week-6 locked external sets is decided in that entry.

## Bonus B1 on dev38 (2026-12-05)

`results/golub_cv/dev38_bonus/`, the same 25 outer folds as the main methods
(checked on the out-of-fold sample sets), BA / AUC:

| Method | BA [95% CI] | AUC |
|---|---|---|
| MLP | 0.942 [0.84–1.00] | 0.996 |
| Autoencoder + LR | 0.940 [0.85–1.00] | 0.997 |
| (EN-LR, main) | 0.937 [0.81–1.00] | 0.989 |
| (SVM, main) | 0.953 [0.86–1.00] | 1.000 |

Neither differs from EN-LR or SVM (|ΔBA| ≤ 0.013, Holm p = 1;
`bonus_vs_main.csv`). What the searches chose: the MLP mostly one hidden
layer of 64 units (14/25) with the two strongest L2 penalties (alpha 10 in
14/25, 1 in 10/25); the autoencoder the 32-unit code (21/25) and C = 100
(16/25). Both are edges of their grids. As registered, the grids are not
changed because of this; the edge choices are reported. About 50 s per outer
fold on the CPU for each model.

## Bonus B1 within Andersson and MILE (2026-12-05)

`results/cohort_cv/{andersson,mile}_bonus/`, the same outer folds as the
main methods (Andersson 5×5, MILE 1×5), BA [95% CI] / AUC:

| Method | Andersson | MILE |
|---|---|---|
| MLP | 0.983 [0.95–1.00] / 0.999 | 0.986 [0.98–1.00] / 0.998 |
| Autoencoder + LR | 0.977 [0.94–1.00] / 0.999 | 0.981 [0.98–0.99] / 0.997 |
| (EN-LR, main) | 0.982 [0.94–1.00] / 1.000 | 0.985 [0.98–0.99] / 0.998 |
| (SVM, main) | 0.977 [0.93–1.00] / 0.999 | 0.985 [0.97–1.00] / 0.999 |

No bonus model differs from EN-LR or SVM (Holm p ≥ 0.73). In MILE the MLP
misses 18 samples, the autoencoder 26, EN-LR and SVM 19 each; seven of the
eight samples that all four main methods miss are also missed by the MLP,
and five by every one of the six models. The MLP errors fall in the same
subtypes as before (AML with normal karyotype 8, T-ALL 5, mature B-ALL
t(8;14) 3); the autoencoder misses more T-ALL (9). Searches: on Andersson
the MLP mostly chose two hidden layers (16/25) and few genes (k = 20 or 50
in 14/25), the autoencoder the 8-unit code (17/25) with C = 0.01 or 1; on
MILE the MLP chose k = 1000–2000. Time per outer fold: Andersson 1–2 min,
MILE 4–6 min.

## Bonus B1 on the locked Golub samples (2026-12-05)

Run once each, as registered, and logged in `results/locked_test_log.json`
(the 34 samples had been opened for the main methods on 2026-12-03).

- **Split** (`results/golub_cv/split_bonus/`, tuned on the 38, tested once on
  the 34): the MLP classifies all 34 correctly (BA 1.000, AUC 1.000; k = 100,
  one hidden layer of 64, alpha 0.01), including sample 66, the AML sample
  that every main method missed. The autoencoder misses four AML samples
  (54, 57, 60, 66) and no ALL (BA 0.857, AUC 0.971; 8-unit code, C = 0.01):
  its ranking is good but the threshold is too high for these AML samples.
  For comparison, EN-LR and SVM reach BA 0.964 (33/34), RF 0.939 and DT 0.914.
  One test sample separates the MLP from EN-LR and SVM, so this is not
  evidence that the MLP is better.
- **All72** (`results/golub_cv/all72_bonus/`, 5×5 nested CV): MLP BA 0.963 /
  AUC 0.994, autoencoder 0.955 / 0.986, against EN-LR 0.963 / 0.995 and SVM
  0.969 / 0.995 from the main run; no difference (Holm p = 1).

## Bonus B1 transfer (2026-12-07)

`results/transfer_bonus/`, cohort z-score only, as registered (27 min).
Golub was read twice, both logged: a smoke test with Andersson as the only
source (its output was kept outside `results/`) and the full run.
Balanced accuracy, with EN-LR / SVM from the main run for comparison:

| Direction | MLP | Autoencoder | EN-LR | SVM |
|---|---|---|---|---|
| Golub → MILE | 0.947 | 0.895 | 0.942 | 0.912 |
| Golub → Andersson | 0.949 | 0.943 | 0.954 | 0.939 |
| MILE → Golub | 0.959 | 0.989 | 0.979 | 0.949 |
| MILE → Andersson | 0.949 | 0.974 | 0.974 | 0.974 |
| Andersson → Golub | **0.889** | 0.500 | 0.620 | 0.560 |
| Andersson → MILE | **0.936** | 0.609 | 0.782 | 0.720 |

`bonus_vs_main.csv` (paired bootstrap, Holm over the 24 comparisons):

- Between Golub and MILE, and from MILE to Andersson, the bonus models are
  close to EN-LR and SVM; the only significant differences there are
  small (MLP 0.035 above SVM and the autoencoder 0.047 below EN-LR, both
  Golub → MILE).
- **From Andersson the MLP transfers where every other model fails:**
  0.889 and 0.936, against 0.56–0.78 for EN-LR, SVM and RF (+0.16 to +0.33
  over EN-LR and SVM, Holm p < 0.001). Its AUC is no higher (0.935 and 0.990);
  the gain is in the threshold. On the prevalence subsets its share of samples
  called AML rises with π (MILE target 0.19 → 0.43 for π 0.1 → 0.6, against
  0.13–0.25 for EN-LR), and its balanced accuracy falls less with π
  (Golub 0.89 → 0.72, MILE 0.94 → 0.86).
- The autoencoder behaves like the linear models but worse: from Andersson
  it calls almost nothing AML (BA 0.500 and 0.609).

This qualifies the K4 conclusion above: the class-mix effect from Andersson
is strong for the linear models, RF and the autoencoder, but one model
trained on the same 121 samples largely avoids it. Why is not established by
this run (one search per source; the MLP from Andersson used k = 100, one
hidden layer of 64 and alpha 0.01). It is reported as an observation, not
explained after the fact.

## Bonus B2 on dev38 and the remaining B2 runs (2026-12-14)

`results/golub_cv/dev38_bonus/` (tabpfn rows): TabPFN v2 BA 0.939
[0.83–1.00], AUC 0.997, recall 0.907, specificity 0.972; no difference from
EN-LR or SVM (Holm p = 1). The inner search chose k = 100 (9/25), 50 (7),
200 (7), 500 (2); about 46 s per outer fold on the CPU.

A bookkeeping fault, fixed before any other B2 run: the dev38 B2 run first
overwrote the B1 files in `dev38_bonus/`. They were restored from git
(commit c3d26cd) and the TabPFN rows added; the bonus scripts now keep the
other bonus methods' rows when they write a bonus folder. No result changed.

The other B2 runs follow the B1 order (Golub split and all72, logged;
Andersson 5×5; MILE 1×5; transfer with the cohort z-score). One change, made
now for cost and before any B2 transfer fit: TabPFN predicts in context, so
each prevalence subset costs a forward pass over the source cohort; the B2
transfer run uses 20 subsets per π instead of 200. Holm in
`transfer_bonus/bonus_vs_main.csv` then runs over the B1 and B2 comparisons
together (36 instead of 24).

## Bonus B2 on the locked Golub samples (2026-12-14)

Run once each, logged. **Split**: TabPFN misses only sample 66, the AML
sample every main method missed (BA 0.964, AUC 1.000). **All72** (5×5):
BA 0.954 [0.91–1.00], AUC 0.996; no difference from EN-LR or SVM (Holm p = 1).
The inner search chose k = 50 in 12/25 folds (200: 5, 100: 4, 500: 4);
about 94 s per outer fold on the CPU.

## Interpretability and training curves (2026-12-14)

Both are descriptive analyses after all models were evaluated; nothing in them
changes a model, a grid or a reported score.

- `run_interpretability.py`: EN-LR refitted in each outer fold with the
  settings its inner search chose in the main run (Golub all72, logged;
  Andersson; MILE); coefficients averaged over folds. On Golub the top genes
  are CD33, CST3, CTSD, MGST1 (AML) and TCF3, CCND3 (ALL); CST3, ZYX and CD33,
  named as AML-high by Golub et al. (claim audit A55), rank 1-8. CST3, CD33,
  MGST1, KIT, APLP2, CD79A, PLAGL1, CTSA, KYNU, LEF1 and PNKD are in the top
  50 of at least two cohorts. MILE's model uses other genes (MPL, DLK1,
  SHISA2).
- `run_loss_curves.py`: MLP and autoencoder refitted in the five outer folds of
  seed 42 with their chosen settings; loss per epoch on the outer training and
  test parts (the test part only draws the curve). The MLP's validation log
  loss stays 10-100 times above its training loss (over-confidence, BA
  unaffected). On Golub and Andersson the autoencoder's training MSE falls to
  about 1e-3 while the held-out MSE stays near 1: it memorises the training
  samples. On MILE both fall together.

## Dropped from the plan (2026-12-14)

The locked external sets MILE stage II (GSE13164) and TARGET RNA-seq are not
used. The course deadline left one or two days, and neither set is required
by the course. Neither was downloaded beyond the GSE13164 metadata seen in
the interim phase, and no model was applied to them, so they remain untouched
for later work. The paper lists them as future work.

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
