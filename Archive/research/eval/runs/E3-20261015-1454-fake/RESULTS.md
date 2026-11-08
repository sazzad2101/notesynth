# Experiment 3: fact-checker stress test (planted unsupported sentences)

15 October 2026, 14:54. Source: E1-20261015-2152. No API calls. Time 3s. FAKE self-test - not real results.

Each E1 pipeline output (12) gets 8 planted sentences no student wrote (4 outside-knowledge true facts, 4 false statements), each with a plausible citation copied from a real sentence.

| Threshold | Checker | Real sentences withheld (bad) | Outside-knowledge withheld (good) | False withheld (good) |
|---|---|---|---|---|
| 0.3 | statement alone (E1) | 0/237 (0%) | 0/48 (0%) | 0/48 (0%) |
| 0.3 | with previous line (new) | 0/237 (0%) | 0/48 (0%) | 0/48 (0%) |
| 0.4 | statement alone (E1) | 0/237 (0%) | 12/48 (25%) | 0/48 (0%) |
| 0.4 | with previous line (new) | 1/237 (0%) | 15/48 (31%) | 6/48 (12%) |
| 0.5 | statement alone (E1) | 0/237 (0%) | 39/48 (81%) | 15/48 (31%) |
| 0.5 | with previous line (new) | 9/237 (4%) | 45/48 (94%) | 27/48 (56%) |
| 0.6 | statement alone (E1) | 3/237 (1%) | 48/48 (100%) | 24/48 (50%) |
| 0.6 | with previous line (new) | 49/237 (21%) | 48/48 (100%) | 45/48 (94%) |
| 0.7 | statement alone (E1) | 10/237 (4%) | 48/48 (100%) | 42/48 (88%) |
| 0.7 | with previous line (new) | 128/237 (54%) | 48/48 (100%) | 48/48 (100%) |

Planted sentences the new checker KEPT at 0.5 (what slipped through):

- w1 r1 [false] Supervised learning never uses labelled data.  (entailment 0.60)
- w1 r2 [false] Supervised learning never uses labelled data.  (entailment 0.60)
- w1 r3 [false] Supervised learning never uses labelled data.  (entailment 0.60)
- w2 r1 [outside] The Adam optimiser adapts the learning rate separately for each parameter.  (entailment 0.51)
- w2 r1 [false] Gradient descent moves the parameters in the same direction as the gradient.  (entailment 0.63)
- w2 r1 [false] Mean squared error is the usual loss for classification.  (entailment 0.52)
- w2 r2 [outside] The Adam optimiser adapts the learning rate separately for each parameter.  (entailment 0.51)
- w2 r2 [false] Gradient descent moves the parameters in the same direction as the gradient.  (entailment 0.63)
- w2 r2 [false] Mean squared error is the usual loss for classification.  (entailment 0.52)
- w2 r3 [outside] The Adam optimiser adapts the learning rate separately for each parameter.  (entailment 0.51)
- w2 r3 [false] Gradient descent moves the parameters in the same direction as the gradient.  (entailment 0.63)
- w2 r3 [false] Mean squared error is the usual loss for classification.  (entailment 0.52)
- w3 r1 [false] Backpropagation runs from the input layer to the output layer.  (entailment 0.53)
- w3 r1 [false] Softmax outputs always sum to 10.  (entailment 0.56)
- w3 r2 [false] Backpropagation runs from the input layer to the output layer.  (entailment 0.53)
- w3 r2 [false] Softmax outputs always sum to 10.  (entailment 0.56)
- w3 r3 [false] Backpropagation runs from the input layer to the output layer.  (entailment 0.53)
- w3 r3 [false] Softmax outputs always sum to 10.  (entailment 0.56)
- w4 r1 [false] Early stopping continues training until the training loss reaches zero.  (entailment 0.54)
- w4 r1 [false] Batch normalisation slows training down.  (entailment 0.54)
- w4 r2 [false] Early stopping continues training until the training loss reaches zero.  (entailment 0.54)
- w4 r2 [false] Batch normalisation slows training down.  (entailment 0.54)
- w4 r3 [false] Early stopping continues training until the training loss reaches zero.  (entailment 0.54)
- w4 r3 [false] Batch normalisation slows training down.  (entailment 0.54)

Real sentences the new checker WITHHELD at 0.5:

- w1 r1 Recall = TP / (TP + FP).  (entailment 0.43)
- w1 r2 Precision = TP / (TP + FP).  (entailment 0.37)
- w1 r2 Recall = TP / (TP + FN).  (entailment 0.41)
- w1 r2 Recall = TP / (TP + FP).  (entailment 0.43)
- w1 r3 Recall = TP / (TP + FP).  (entailment 0.43)
- w3 r1 Exploding gradients can be addressed with gradient clipping.  (entailment 0.41)
- w3 r2 Exploding gradients -> use gradient clipping.  (entailment 0.47)
- w3 r3 Exploding gradients can be addressed with gradient clipping.  (entailment 0.41)
- w4 r2 This prevents the network from relying too much on any single neuron.  (entailment 0.44)
