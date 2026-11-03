"""Unit tests for the personal-remark filter (pipeline/personal.py). Run: pytest tests/"""
import pytest

from notesynth.pipeline.personal import clean_line, split_personal

PERSONAL_LINES = [
    "(Ask Dr. Lee next class why k is usually 5 or 10)",
    "(i dont really get underfitting, revise this)",
    "quiz week 3!",
    "TODO: redo tut Q3",
    "lol this part was confusing",
    "NB: Prof said MSE vs cross-entropy is a favourite exam question",
    "(missed the first ten minutes - get slides from Aisyah)",
    "ask aisyah abt init",
    "rewatch lecture @ 30min for dropout part",
    "(idk if this is right)",
    "assignment due wk 6",
    "check slides p.14",
    "idk if this is on the quiz",
    "!!!",
]

INLINE = [  # (line, what must remain)
    ("Precision = TP / (TP + FP) and recall = TP / (TP + FN). ★ exam", "Precision = TP / (TP + FP) and recall = TP / (TP + FN)."),
    ("test set: use once at end only!!", "test set: use once at end only"),
    ("the test set is what we use to tune the hyperparameters ??", "the test set is what we use to tune the hyperparameters"),
    ("   - Three sets: training, validation, test. [REF: slide 12]", "Three sets: training, validation, test."),
    ("Gradient descent moves every parameter against the gradient. (cf. textbook p.42)", "Gradient descent moves every parameter against the gradient."),
    ("Problem: if the loss is not convex, GD can get stuck in a local minimum.  <- ask in tutorial",
     "Problem: if the loss is not convex, GD can get stuck in a local minimum."),
    ("GD = move against the gradient !!!", "GD = move against the gradient"),
    ("backprop = gradient of loss wrt every weight ***", "backprop = gradient of loss wrt every weight"),
    ("Backpropogation finds the gradient of the loss for each weight. (see recording 14:20)", "Backpropogation finds the gradient of the loss for each weight."),
    ("relu gives values between 0 and 1 ?? not sure", "relu gives values between 0 and 1"),
    ("   - L1: drives some weights to exactly zero (sparse).  (imp!)", "L1: drives some weights to exactly zero (sparse)."),
]

CONTENT = [  # must come through unchanged
    "the test set is used only once",
    "SGD: 1 sample per update, noisy but fast",
    "lr too small -> v slow",
    "w <- w - lr * grad",
    "relu = max(0,x)",
    "Dropout is also used when the model makes predictions, so the output stays consistant.",
    "=> net cant rely on any one neuron",
    "Exploding gradients -> use gradient clipping.",
    "ReLU helps b/c derivative = 1 for x > 0",
    "sigmoid/tanh saturate -> derivative ~0",
    "We ask the model to predict a probability for each class.",
    "The test set estimates performance on unseen data.",
]


@pytest.mark.parametrize("line", PERSONAL_LINES)
def test_whole_line_personal(line):
    kept, removed = clean_line(line)
    assert kept is None and removed


@pytest.mark.parametrize("line,expected", INLINE)
def test_inline_fragment_removed(line, expected):
    kept, removed = clean_line(line)
    assert kept == expected and removed


@pytest.mark.parametrize("line", CONTENT)
def test_content_untouched(line):
    kept, removed = clean_line(line)
    assert kept == line.strip() and removed == []


def test_split_personal_whole_note():
    note = "Backprop = chain rule ★\nask Aisyah for slides\nrelu = max(0,x)\n"
    shared, removed = split_personal(note)
    assert shared == "Backprop = chain rule\nrelu = max(0,x)"
    assert "ask Aisyah for slides" in removed
