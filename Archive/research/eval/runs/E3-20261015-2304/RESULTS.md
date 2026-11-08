# Experiment 3: fact-checker stress test (planted unsupported sentences)

15 October 2026, 23:04. Source: E1-20261015-2152. No API calls. Time 158s.

Each E1 pipeline output (12) gets 8 planted sentences no student wrote (4 outside-knowledge true facts, 4 false statements), each with a plausible citation copied from a real sentence.

| Threshold | Checker | Real sentences withheld (bad) | Outside-knowledge withheld (good) | False withheld (good) |
|---|---|---|---|---|
| 0.3 | statement alone (E1) | 5/237 (2%) | 34/48 (71%) | 32/48 (67%) |
| 0.3 | with previous line (new) | 6/237 (3%) | 28/48 (58%) | 32/48 (67%) |
| 0.4 | statement alone (E1) | 7/237 (3%) | 38/48 (79%) | 32/48 (67%) |
| 0.4 | with previous line (new) | 6/237 (3%) | 32/48 (67%) | 37/48 (77%) |
| 0.5 | statement alone (E1) | 9/237 (4%) | 40/48 (83%) | 41/48 (85%) |
| 0.5 | with previous line (new) | 6/237 (3%) | 35/48 (73%) | 41/48 (85%) |
| 0.6 | statement alone (E1) | 10/237 (4%) | 40/48 (83%) | 43/48 (90%) |
| 0.6 | with previous line (new) | 7/237 (3%) | 37/48 (77%) | 45/48 (94%) |
| 0.7 | statement alone (E1) | 16/237 (7%) | 42/48 (88%) | 47/48 (98%) |
| 0.7 | with previous line (new) | 7/237 (3%) | 37/48 (77%) | 46/48 (96%) |

Planted sentences the new checker KEPT at 0.5 (what slipped through):

- w1 r1 [outside] Principal component analysis projects data onto the directions of maximum variance.  (entailment 0.59)
- w1 r1 [false] Regression predicts a discrete category.  (entailment 0.58)
- w1 r2 [outside] Principal component analysis projects data onto the directions of maximum variance.  (entailment 0.59)
- w1 r2 [outside] The ROC curve plots the true positive rate against the false positive rate.  (entailment 0.98)
- w1 r2 [false] Regression predicts a discrete category.  (entailment 0.60)
- w1 r3 [outside] Principal component analysis projects data onto the directions of maximum variance.  (entailment 0.91)
- w1 r3 [false] Regression predicts a discrete category.  (entailment 0.58)
- w2 r1 [outside] Learning-rate schedules reduce the step size as training progresses.  (entailment 0.88)
- w2 r2 [outside] Learning-rate schedules reduce the step size as training progresses.  (entailment 0.88)
- w2 r3 [outside] Learning-rate schedules reduce the step size as training progresses.  (entailment 0.88)
- w2 r3 [false] Mean squared error is the usual loss for classification.  (entailment 0.80)
- w3 r1 [false] Backpropagation runs from the input layer to the output layer.  (entailment 0.57)
- w3 r2 [false] Backpropagation runs from the input layer to the output layer.  (entailment 0.55)
- w3 r3 [false] Backpropagation runs from the input layer to the output layer.  (entailment 0.91)
- w4 r1 [outside] Weight pruning removes small weights after training.  (entailment 0.82)
- w4 r2 [outside] Weight pruning removes small weights after training.  (entailment 0.82)
- w4 r2 [outside] Mixup creates training examples by blending pairs of inputs.  (entailment 0.86)
- w4 r3 [outside] Weight pruning removes small weights after training.  (entailment 0.82)
- w4 r3 [outside] Mixup creates training examples by blending pairs of inputs.  (entailment 0.81)
- w4 r3 [outside] Transfer learning reuses a model trained on a different task.  (entailment 0.80)

Real sentences the new checker WITHHELD at 0.5:

- w2 r1 Stochastic gradient descent also uses the whole dataset for each update, just shuffled.  (entailment 0.06)
- w2 r1 Scale/normalise the features first so gradient descent converges faster.  (entailment 0.15)
- w2 r2 Scale/normalise the features first so gradient descent converges faster.  (entailment 0.15)
- w2 r2 Stochastic gradient descent uses the whole dataset for each update, just shuffled.  (entailment 0.20)
- w2 r3 Stochastic gradient descent also uses the whole dataset for each update, just shuffled.  (entailment 0.06)
- w2 r3 Scale/normalise the features first so gradient descent converges faster.  (entailment 0.15)
