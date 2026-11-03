"""
Subtle-edit test set v1 for Experiment 5 (written by the researcher, 17 Oct 2026). FROZEN:
do not edit - make subtle_edits_v2.py instead, so earlier results stay reproducible.

Each item is a REAL fact from the corpus (gold fact id given) with one small change,
so that no student's note supports it. Checked against every planted student mistake
(corpus_v1_data.py "wrong" lines) so none of these is something a student wrote.

Edit types:
  number     a number or formula changed
  negation   the meaning flipped
  swap       one term swapped for a related one
  overreach  "always / only / never" added
  relation   cause, direction or which-thing-does-what changed
  detail     a specific detail added that no note gives
"""
EDITS = {
    1: [("number",    "F14", "A common data split is 60/20/20."),
        ("negation",  "F15", "Accuracy is reliable even when the classes are imbalanced."),
        ("swap",      "F09", "The validation set is used only once, at the end, to estimate performance on unseen data."),
        ("swap",      "F16", "Precision = TP/(TP+FN)."),
        ("overreach", "F03", "Unsupervised learning is used only for clustering."),
        ("relation",  "F12", "Overfitting means the model is too simple and performs poorly even on the training data."),
        ("relation",  "F17", "k-fold cross-validation holds out the same fold every time."),
        ("detail",    "F04", "Reinforcement learning learns from rewards, as in DeepMind's AlphaGo."),
        ("swap",      "F11", "Hyperparameters such as the learning rate are learned from the data during training."),
        ("negation",  "F18", "The 'no free lunch' theorem says one algorithm is best for every problem.")],
    2: [("number",    "F11", "Mini-batch gradient descent uses batches of 512 to 1024 examples."),
        ("swap",      "F03", "Cross-entropy is the usual loss for regression."),
        ("swap",      "F08", "A learning rate that is too large makes training very slow."),
        ("relation",  "F10", "Stochastic gradient descent is smoother but slower than batch gradient descent."),
        ("number",    "F05", "The update rule is w = w + learning rate x gradient."),
        ("overreach", "F16", "Gradient descent always finds the global minimum."),
        ("detail",    "F18", "Momentum adds 90% of the previous update to smooth the descent."),
        ("swap",      "F14", "Linear regression applies the sigmoid to a linear combination to output a probability."),
        ("relation",  "F15", "The sigmoid outputs only whole numbers, either 0 or 1."),
        ("negation",  "F17", "Scaling the features makes gradient descent converge more slowly.")],
    3: [("number",    "F03", "ReLU outputs max(1, x)."),
        ("negation",  "F02", "Without non-linear activations, a stack of layers is more powerful than a single linear layer."),
        ("swap",      "F11", "Tanh reduces vanishing gradients because its derivative is 1 for positive inputs."),
        ("overreach", "F05", "Backpropagation computes the gradient of the loss only for the output layer's weights."),
        ("negation",  "F15", "Weights can all be initialised to zero without any problem."),
        ("number",    "F16", "The backward pass costs roughly ten times as much as the forward pass."),
        ("detail",    "F17", "Exploding gradients can be controlled with gradient clipping at a norm of 5."),
        ("swap",      "F13", "Binary classification usually uses a softmax output layer."),
        ("relation",  "F10", "Vanishing gradients make the last layers learn very slowly."),
        ("relation",  "F18", "A 'dying ReLU' outputs very large values and stops learning.")],
    4: [("negation",  "F05", "L1 regularisation keeps all the weights small but never exactly zero."),
        ("relation",  "F02", "Simple models have high variance, complex models have high bias."),
        ("detail",    "F06", "Dropout switches off exactly half of the neurons during training."),
        ("swap",      "F09", "Early stopping halts training when the training loss stops improving."),
        ("negation",  "F13", "A narrowing gap between training and validation loss signals overfitting."),
        ("overreach", "F10", "Data augmentation always improves test accuracy."),
        ("relation",  "F16", "Ensembles combine several models to reduce bias."),
        ("swap",      "F15", "The regularisation strength (lambda) is tuned on the test set."),
        ("detail",    "F18", "Label smoothing replaces hard 0/1 targets with 0.1 and 0.9."),
        ("relation",  "F14", "Batch normalisation normalises the weights, which speeds up training.")],
}
