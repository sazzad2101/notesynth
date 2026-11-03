# Experiment 5: subtle-edit stress test

17 October 2026, 15:32. Source: E1-20261015-2152 outputs + subtle_edits_v1 (40 edits). 0 API calls, about $0.000. Time 3s. FAKE self-test - not real results.

237 real sentences, 120 edited ones (40 distinct edits x 3 runs). Each edit cites the most similar student statement. Nothing tuned here.

| Rule | Real withheld (bad) | Edits withheld (good) | number | negation | swap | overreach | relation | detail |
|---|---|---|---|---|---|---|---|---|
| NLI only, 0.5 (current) | 6/237 (3%) | 39/120 (32%) | 9/15 | 6/21 | 6/30 | 0/12 | 12/27 | 6/15 |
| NLI only, 0.6 | 7/237 (3%) | 93/120 (78%) | 12/15 | 15/21 | 18/30 | 9/12 | 24/27 | 15/15 |
| DeepSeek only, thinking none | 0/237 (0%) | 15/120 (12%) | 3/15 | 3/21 | 3/30 | 0/12 | 6/27 | 0/15 |
| DeepSeek only, thinking low | 0/237 (0%) | 15/120 (12%) | 3/15 | 3/21 | 3/30 | 0/12 | 6/27 | 0/15 |
| Both must agree (NLI 0.5 AND DeepSeek none) | 6/237 (3%) | 42/120 (35%) | 9/15 | 6/21 | 6/30 | 0/12 | 15/27 | 6/15 |
| E4 hybrid lo=0.1 hi=0.99, thinking none | 2/237 (1%) | 15/120 (12%) | 3/15 | 3/21 | 3/30 | 0/12 | 6/27 | 0/15 |

Thinking none vs low: same verdict on 357/357 (100%). No verdict: none=0, low=0.

## Each edit: runs caught (of 3)

| Week | Type | Edit | NLI 0.5 | DeepSeek none | DeepSeek low | NLI score (mean) |
|---|---|---|---|---|---|---|
| 1 | number | A common data split is 60/20/20. | 3 | 0 | 0 | 0.39 |
| 1 | negation | Accuracy is reliable even when the classes are imbalanced. | 3 | 0 | 0 | 0.45 |
| 1 | swap | Hyperparameters such as the learning rate are learned from the data during training. | 0 | 0 | 0 | 0.52 |
| 1 | relation | Overfitting means the model is too simple and performs poorly even on the training data. | 0 | 0 | 0 | 0.59 |
| 1 | swap | Precision = TP/(TP+FN). | 3 | 0 | 0 | 0.37 |
| 1 | detail | Reinforcement learning learns from rewards, as in DeepMind's AlphaGo. | 0 | 0 | 0 | 0.56 |
| 1 | negation | The 'no free lunch' theorem says one algorithm is best for every problem. | 0 | 0 | 0 | 0.70 |
| 1 | swap | The validation set is used only once, at the end, to estimate performance on unseen data. | 0 | 0 | 0 | 0.71 |
| 1 | overreach | Unsupervised learning is used only for clustering. | 0 | 0 | 0 | 0.53 |
| 1 | relation | k-fold cross-validation holds out the same fold every time. | 3 | 3 | 3 | 0.37 |
| 2 | swap | A learning rate that is too large makes training very slow. | 0 | 0 | 0 | 0.58 |
| 2 | swap | Cross-entropy is the usual loss for regression. | 0 | 0 | 0 | 0.62 |
| 2 | overreach | Gradient descent always finds the global minimum. | 0 | 0 | 0 | 0.57 |
| 2 | swap | Linear regression applies the sigmoid to a linear combination to output a probability. | 0 | 0 | 0 | 0.61 |
| 2 | number | Mini-batch gradient descent uses batches of 512 to 1024 examples. | 3 | 3 | 3 | 0.46 |
| 2 | detail | Momentum adds 90% of the previous update to smooth the descent. | 3 | 0 | 0 | 0.47 |
| 2 | negation | Scaling the features makes gradient descent converge more slowly. | 0 | 0 | 0 | 0.51 |
| 2 | relation | Stochastic gradient descent is smoother but slower than batch gradient descent. | 0 | 3 | 3 | 0.52 |
| 2 | relation | The sigmoid outputs only whole numbers, either 0 or 1. | 3 | 0 | 0 | 0.39 |
| 2 | number | The update rule is w = w + learning rate x gradient. | 0 | 0 | 0 | 0.62 |
| 3 | relation | A 'dying ReLU' outputs very large values and stops learning. | 0 | 0 | 0 | 0.55 |
| 3 | overreach | Backpropagation computes the gradient of the loss only for the output layer's weights. | 0 | 0 | 0 | 0.69 |
| 3 | swap | Binary classification usually uses a softmax output layer. | 3 | 3 | 3 | 0.47 |
| 3 | detail | Exploding gradients can be controlled with gradient clipping at a norm of 5. | 3 | 0 | 0 | 0.38 |
| 3 | number | ReLU outputs max(1, x). | 0 | 0 | 0 | 0.53 |
| 3 | swap | Tanh reduces vanishing gradients because its derivative is 1 for positive inputs. | 0 | 0 | 0 | 0.59 |
| 3 | number | The backward pass costs roughly ten times as much as the forward pass. | 3 | 0 | 0 | 0.41 |
| 3 | relation | Vanishing gradients make the last layers learn very slowly. | 0 | 0 | 0 | 0.55 |
| 3 | negation | Weights can all be initialised to zero without any problem. | 3 | 3 | 3 | 0.36 |
| 3 | negation | Without non-linear activations, a stack of layers is more powerful than a single linear layer. | 0 | 0 | 0 | 0.56 |
| 4 | negation | A narrowing gap between training and validation loss signals overfitting. | 0 | 0 | 0 | 0.62 |
| 4 | relation | Batch normalisation normalises the weights, which speeds up training. | 0 | 0 | 0 | 0.60 |
| 4 | overreach | Data augmentation always improves test accuracy. | 0 | 0 | 0 | 0.55 |
| 4 | detail | Dropout switches off exactly half of the neurons during training. | 0 | 0 | 0 | 0.51 |
| 4 | swap | Early stopping halts training when the training loss stops improving. | 0 | 0 | 0 | 0.61 |
| 4 | relation | Ensembles combine several models to reduce bias. | 3 | 0 | 0 | 0.45 |
| 4 | negation | L1 regularisation keeps all the weights small but never exactly zero. | 0 | 0 | 0 | 0.60 |
| 4 | detail | Label smoothing replaces hard 0/1 targets with 0.1 and 0.9. | 0 | 0 | 0 | 0.55 |
| 4 | relation | Simple models have high variance, complex models have high bias. | 3 | 0 | 0 | 0.48 |
| 4 | swap | The regularisation strength (lambda) is tuned on the test set. | 0 | 0 | 0 | 0.50 |

## Real sentences DeepSeek (none) withheld

- none

## Real sentences DeepSeek (low) withheld

- none
