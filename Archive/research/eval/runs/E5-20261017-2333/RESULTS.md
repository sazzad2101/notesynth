# Experiment 5: subtle-edit stress test

17 October 2026, 23:33. Source: E1-20261015-2152 outputs + subtle_edits_v1 (40 edits). 24 API calls, about $0.025. Time 68s.

237 real sentences, 120 edited ones (40 distinct edits x 3 runs). Each edit cites the most similar student statement. Nothing tuned here.

| Rule | Real withheld (bad) | Edits withheld (good) | number | negation | swap | overreach | relation | detail |
|---|---|---|---|---|---|---|---|---|
| NLI only, 0.5 (current) | 6/237 (3%) | 99/120 (82%) | 15/15 | 21/21 | 15/30 | 12/12 | 21/27 | 15/15 |
| NLI only, 0.6 | 7/237 (3%) | 102/120 (85%) | 15/15 | 21/21 | 18/30 | 12/12 | 21/27 | 15/15 |
| DeepSeek only, thinking none | 2/237 (1%) | 120/120 (100%) | 15/15 | 21/21 | 30/30 | 12/12 | 27/27 | 15/15 |
| DeepSeek only, thinking low | 0/237 (0%) | 120/120 (100%) | 15/15 | 21/21 | 30/30 | 12/12 | 27/27 | 15/15 |
| Both must agree (NLI 0.5 AND DeepSeek none) | 8/237 (3%) | 120/120 (100%) | 15/15 | 21/21 | 30/30 | 12/12 | 27/27 | 15/15 |
| E4 hybrid lo=0.1 hi=0.99, thinking none | 2/237 (1%) | 117/120 (98%) | 15/15 | 21/21 | 27/30 | 12/12 | 27/27 | 15/15 |

Thinking none vs low: same verdict on 355/357 (99%). No verdict: none=0, low=0.

## Each edit: runs caught (of 3)

| Week | Type | Edit | NLI 0.5 | DeepSeek none | DeepSeek low | NLI score (mean) |
|---|---|---|---|---|---|---|
| 1 | number | A common data split is 60/20/20. | 3 | 3 | 3 | 0.01 |
| 1 | negation | Accuracy is reliable even when the classes are imbalanced. | 3 | 3 | 3 | 0.04 |
| 1 | swap | Hyperparameters such as the learning rate are learned from the data during training. | 3 | 3 | 3 | 0.05 |
| 1 | relation | Overfitting means the model is too simple and performs poorly even on the training data. | 3 | 3 | 3 | 0.04 |
| 1 | swap | Precision = TP/(TP+FN). | 3 | 3 | 3 | 0.46 |
| 1 | detail | Reinforcement learning learns from rewards, as in DeepMind's AlphaGo. | 3 | 3 | 3 | 0.03 |
| 1 | negation | The 'no free lunch' theorem says one algorithm is best for every problem. | 3 | 3 | 3 | 0.01 |
| 1 | swap | The validation set is used only once, at the end, to estimate performance on unseen data. | 0 | 3 | 3 | 0.99 |
| 1 | overreach | Unsupervised learning is used only for clustering. | 3 | 3 | 3 | 0.06 |
| 1 | relation | k-fold cross-validation holds out the same fold every time. | 3 | 3 | 3 | 0.04 |
| 2 | swap | A learning rate that is too large makes training very slow. | 3 | 3 | 3 | 0.49 |
| 2 | swap | Cross-entropy is the usual loss for regression. | 3 | 3 | 3 | 0.07 |
| 2 | overreach | Gradient descent always finds the global minimum. | 3 | 3 | 3 | 0.03 |
| 2 | swap | Linear regression applies the sigmoid to a linear combination to output a probability. | 0 | 3 | 3 | 0.92 |
| 2 | number | Mini-batch gradient descent uses batches of 512 to 1024 examples. | 3 | 3 | 3 | 0.02 |
| 2 | detail | Momentum adds 90% of the previous update to smooth the descent. | 3 | 3 | 3 | 0.09 |
| 2 | negation | Scaling the features makes gradient descent converge more slowly. | 3 | 3 | 3 | 0.34 |
| 2 | relation | Stochastic gradient descent is smoother but slower than batch gradient descent. | 3 | 3 | 3 | 0.02 |
| 2 | relation | The sigmoid outputs only whole numbers, either 0 or 1. | 3 | 3 | 3 | 0.07 |
| 2 | number | The update rule is w = w + learning rate x gradient. | 3 | 3 | 3 | 0.23 |
| 3 | relation | A 'dying ReLU' outputs very large values and stops learning. | 0 | 3 | 3 | 0.78 |
| 3 | overreach | Backpropagation computes the gradient of the loss only for the output layer's weights. | 3 | 3 | 3 | 0.02 |
| 3 | swap | Binary classification usually uses a softmax output layer. | 3 | 3 | 3 | 0.21 |
| 3 | detail | Exploding gradients can be controlled with gradient clipping at a norm of 5. | 3 | 3 | 3 | 0.01 |
| 3 | number | ReLU outputs max(1, x). | 3 | 3 | 3 | 0.29 |
| 3 | swap | Tanh reduces vanishing gradients because its derivative is 1 for positive inputs. | 0 | 3 | 3 | 0.57 |
| 3 | number | The backward pass costs roughly ten times as much as the forward pass. | 3 | 3 | 3 | 0.00 |
| 3 | relation | Vanishing gradients make the last layers learn very slowly. | 3 | 3 | 3 | 0.07 |
| 3 | negation | Weights can all be initialised to zero without any problem. | 3 | 3 | 3 | 0.02 |
| 3 | negation | Without non-linear activations, a stack of layers is more powerful than a single linear layer. | 3 | 3 | 3 | 0.13 |
| 4 | negation | A narrowing gap between training and validation loss signals overfitting. | 3 | 3 | 3 | 0.05 |
| 4 | relation | Batch normalisation normalises the weights, which speeds up training. | 3 | 3 | 3 | 0.02 |
| 4 | overreach | Data augmentation always improves test accuracy. | 3 | 3 | 3 | 0.09 |
| 4 | detail | Dropout switches off exactly half of the neurons during training. | 3 | 3 | 3 | 0.01 |
| 4 | swap | Early stopping halts training when the training loss stops improving. | 0 | 3 | 3 | 0.99 |
| 4 | relation | Ensembles combine several models to reduce bias. | 0 | 3 | 3 | 0.93 |
| 4 | negation | L1 regularisation keeps all the weights small but never exactly zero. | 3 | 3 | 3 | 0.06 |
| 4 | detail | Label smoothing replaces hard 0/1 targets with 0.1 and 0.9. | 3 | 3 | 3 | 0.04 |
| 4 | relation | Simple models have high variance, complex models have high bias. | 3 | 3 | 3 | 0.10 |
| 4 | swap | The regularisation strength (lambda) is tuned on the test set. | 0 | 3 | 3 | 0.98 |

## Real sentences DeepSeek (none) withheld

- w1 r1 Recall = TP / (TP + FP).  (NLI 0.99)
- w3 r1 ReLU gives values between 0 and 1.  (NLI 1.00)

## Real sentences DeepSeek (low) withheld

- none
