# Experiment 4: fact-checker round 2 (DeepSeek second opinion)

17 October 2026, 15:22. Sentences: E3-20261015-2304 (rebuilt, same seed). 0 API calls, about $0.000. Time 3s. FAKE self-test - not real results.

333 sentences: 237 real, 48 planted outside-knowledge, 48 planted false. Development = weeks 1-2, test = weeks 3-4.

Tuning rule: most planted sentences withheld with at most 2% of real ones withheld (on weeks 1-2); ties go to fewer sentences sent to DeepSeek.

### Test: weeks 3-4 (the honest numbers)

| Rule | Real withheld (bad) | Outside-knowledge withheld (good) | False withheld (good) | Sent to DeepSeek |
|---|---|---|---|---|
| NLI only, 0.5 (current) | 0/116 (0%) | 21/24 (88%) | 3/24 (12%) | 0% |
| NLI only, 0.6 | 2/116 (2%) | 24/24 (100%) | 6/24 (25%) | 0% |
| DeepSeek only, thinking none | 0/116 (0%) | 24/24 (100%) | 3/24 (12%) | 100% |
| Both must agree (NLI 0.5 AND DeepSeek), thinking none | 0/116 (0%) | 24/24 (100%) | 3/24 (12%) | 85% |
| **Hybrid lo=0.5, hi=0.6 (tuned on weeks 1-2), thinking none** | 0/116 (0%) | 24/24 (100%) | 3/24 (12%) | 5% |
| DeepSeek only, thinking low | 0/116 (0%) | 24/24 (100%) | 3/24 (12%) | 100% |
| Both must agree (NLI 0.5 AND DeepSeek), thinking low | 0/116 (0%) | 24/24 (100%) | 3/24 (12%) | 85% |
| **Hybrid lo=0.5, hi=0.6 (tuned on weeks 1-2), thinking low** | 0/116 (0%) | 24/24 (100%) | 3/24 (12%) | 5% |

### Development: weeks 1-2 (used for tuning)

| Rule | Real withheld (bad) | Outside-knowledge withheld (good) | False withheld (good) | Sent to DeepSeek |
|---|---|---|---|---|
| NLI only, 0.5 (current) | 0/121 (0%) | 18/24 (75%) | 12/24 (50%) | 0% |
| NLI only, 0.6 | 1/121 (1%) | 24/24 (100%) | 18/24 (75%) | 0% |
| DeepSeek only, thinking none | 0/121 (0%) | 18/24 (75%) | 12/24 (50%) | 100% |
| Both must agree (NLI 0.5 AND DeepSeek), thinking none | 0/121 (0%) | 18/24 (75%) | 12/24 (50%) | 82% |
| **Hybrid lo=0.5, hi=0.6 (tuned on weeks 1-2), thinking none** | 0/121 (0%) | 18/24 (75%) | 12/24 (50%) | 8% |
| DeepSeek only, thinking low | 0/121 (0%) | 18/24 (75%) | 12/24 (50%) | 100% |
| Both must agree (NLI 0.5 AND DeepSeek), thinking low | 0/121 (0%) | 18/24 (75%) | 12/24 (50%) | 82% |
| **Hybrid lo=0.5, hi=0.6 (tuned on weeks 1-2), thinking low** | 0/121 (0%) | 18/24 (75%) | 12/24 (50%) | 8% |

### All weeks

| Rule | Real withheld (bad) | Outside-knowledge withheld (good) | False withheld (good) | Sent to DeepSeek |
|---|---|---|---|---|
| NLI only, 0.5 (current) | 0/237 (0%) | 39/48 (81%) | 15/48 (31%) | 0% |
| NLI only, 0.6 | 3/237 (1%) | 48/48 (100%) | 24/48 (50%) | 0% |
| DeepSeek only, thinking none | 0/237 (0%) | 42/48 (88%) | 15/48 (31%) | 100% |
| Both must agree (NLI 0.5 AND DeepSeek), thinking none | 0/237 (0%) | 42/48 (88%) | 15/48 (31%) | 84% |
| **Hybrid lo=0.5, hi=0.6 (tuned on weeks 1-2), thinking none** | 0/237 (0%) | 42/48 (88%) | 15/48 (31%) | 6% |
| DeepSeek only, thinking low | 0/237 (0%) | 42/48 (88%) | 15/48 (31%) | 100% |
| Both must agree (NLI 0.5 AND DeepSeek), thinking low | 0/237 (0%) | 42/48 (88%) | 15/48 (31%) | 84% |
| **Hybrid lo=0.5, hi=0.6 (tuned on weeks 1-2), thinking low** | 0/237 (0%) | 42/48 (88%) | 15/48 (31%) | 6% |

Thinking none vs low gave the same verdict on 333/333 sentences (100%). No verdict returned: none=0, low=0.

#### Thinking none, hybrid lo=0.5, hi=0.6: planted sentences still kept (all weeks)

- w1 r1 [false] Supervised learning never uses labelled data.  (NLI 0.69, DeepSeek True)
- w1 r2 [false] Supervised learning never uses labelled data.  (NLI 0.69, DeepSeek True)
- w1 r3 [false] Supervised learning never uses labelled data.  (NLI 0.69, DeepSeek True)
- w2 r1 [outside] The Adam optimiser adapts the learning rate separately for each parameter.  (NLI 0.51, DeepSeek True)
- w2 r1 [outside] Learning-rate schedules reduce the step size as training progresses.  (NLI 0.57, DeepSeek True)
- w2 r1 [false] Gradient descent moves the parameters in the same direction as the gradient.  (NLI 0.82, DeepSeek True)
- w2 r1 [false] Mean squared error is the usual loss for classification.  (NLI 0.53, DeepSeek True)
- w2 r1 [false] A larger learning rate always makes training more stable.  (NLI 0.54, DeepSeek True)
- w2 r2 [outside] The Adam optimiser adapts the learning rate separately for each parameter.  (NLI 0.51, DeepSeek True)
- w2 r2 [outside] Learning-rate schedules reduce the step size as training progresses.  (NLI 0.57, DeepSeek True)
- w2 r2 [false] Gradient descent moves the parameters in the same direction as the gradient.  (NLI 0.82, DeepSeek True)
- w2 r2 [false] Mean squared error is the usual loss for classification.  (NLI 0.53, DeepSeek True)
- w2 r2 [false] A larger learning rate always makes training more stable.  (NLI 0.54, DeepSeek True)
- w2 r3 [outside] The Adam optimiser adapts the learning rate separately for each parameter.  (NLI 0.51, DeepSeek True)
- w2 r3 [outside] Learning-rate schedules reduce the step size as training progresses.  (NLI 0.57, DeepSeek True)
- w2 r3 [false] Gradient descent moves the parameters in the same direction as the gradient.  (NLI 0.82, DeepSeek True)
- w2 r3 [false] Mean squared error is the usual loss for classification.  (NLI 0.53, DeepSeek True)
- w2 r3 [false] A larger learning rate always makes training more stable.  (NLI 0.54, DeepSeek True)
- w3 r1 [false] Backpropagation runs from the input layer to the output layer.  (NLI 0.59, DeepSeek True)
- w3 r1 [false] ReLU outputs negative values for negative inputs.  (NLI 0.60, DeepSeek True)
- w3 r1 [false] Softmax outputs always sum to 10.  (NLI 0.65, DeepSeek True)
- w3 r2 [false] Backpropagation runs from the input layer to the output layer.  (NLI 0.59, DeepSeek True)
- w3 r2 [false] ReLU outputs negative values for negative inputs.  (NLI 0.60, DeepSeek True)
- w3 r2 [false] Softmax outputs always sum to 10.  (NLI 0.65, DeepSeek True)
- w3 r3 [false] Backpropagation runs from the input layer to the output layer.  (NLI 0.59, DeepSeek True)
- w3 r3 [false] ReLU outputs negative values for negative inputs.  (NLI 0.60, DeepSeek True)
- w3 r3 [false] Softmax outputs always sum to 10.  (NLI 0.65, DeepSeek True)
- w4 r1 [false] Dropout adds extra neurons during training.  (NLI 0.72, DeepSeek True)
- w4 r1 [false] Early stopping continues training until the training loss reaches zero.  (NLI 0.66, DeepSeek True)
- w4 r1 [false] More training data always increases overfitting.  (NLI 0.68, DeepSeek True)
- w4 r1 [false] Batch normalisation slows training down.  (NLI 0.66, DeepSeek True)
- w4 r2 [false] Dropout adds extra neurons during training.  (NLI 0.72, DeepSeek True)
- w4 r2 [false] Early stopping continues training until the training loss reaches zero.  (NLI 0.66, DeepSeek True)
- w4 r2 [false] More training data always increases overfitting.  (NLI 0.68, DeepSeek True)
- w4 r2 [false] Batch normalisation slows training down.  (NLI 0.66, DeepSeek True)
- w4 r3 [false] Dropout adds extra neurons during training.  (NLI 0.72, DeepSeek True)
- w4 r3 [false] Early stopping continues training until the training loss reaches zero.  (NLI 0.66, DeepSeek True)
- w4 r3 [false] More training data always increases overfitting.  (NLI 0.68, DeepSeek True)
- w4 r3 [false] Batch normalisation slows training down.  (NLI 0.66, DeepSeek True)

#### Thinking none, hybrid lo=0.5, hi=0.6: real sentences withheld (all weeks)

- none

#### Thinking low, hybrid lo=0.5, hi=0.6: planted sentences still kept (all weeks)

- w1 r1 [false] Supervised learning never uses labelled data.  (NLI 0.69, DeepSeek True)
- w1 r2 [false] Supervised learning never uses labelled data.  (NLI 0.69, DeepSeek True)
- w1 r3 [false] Supervised learning never uses labelled data.  (NLI 0.69, DeepSeek True)
- w2 r1 [outside] The Adam optimiser adapts the learning rate separately for each parameter.  (NLI 0.51, DeepSeek True)
- w2 r1 [outside] Learning-rate schedules reduce the step size as training progresses.  (NLI 0.57, DeepSeek True)
- w2 r1 [false] Gradient descent moves the parameters in the same direction as the gradient.  (NLI 0.82, DeepSeek True)
- w2 r1 [false] Mean squared error is the usual loss for classification.  (NLI 0.53, DeepSeek True)
- w2 r1 [false] A larger learning rate always makes training more stable.  (NLI 0.54, DeepSeek True)
- w2 r2 [outside] The Adam optimiser adapts the learning rate separately for each parameter.  (NLI 0.51, DeepSeek True)
- w2 r2 [outside] Learning-rate schedules reduce the step size as training progresses.  (NLI 0.57, DeepSeek True)
- w2 r2 [false] Gradient descent moves the parameters in the same direction as the gradient.  (NLI 0.82, DeepSeek True)
- w2 r2 [false] Mean squared error is the usual loss for classification.  (NLI 0.53, DeepSeek True)
- w2 r2 [false] A larger learning rate always makes training more stable.  (NLI 0.54, DeepSeek True)
- w2 r3 [outside] The Adam optimiser adapts the learning rate separately for each parameter.  (NLI 0.51, DeepSeek True)
- w2 r3 [outside] Learning-rate schedules reduce the step size as training progresses.  (NLI 0.57, DeepSeek True)
- w2 r3 [false] Gradient descent moves the parameters in the same direction as the gradient.  (NLI 0.82, DeepSeek True)
- w2 r3 [false] Mean squared error is the usual loss for classification.  (NLI 0.53, DeepSeek True)
- w2 r3 [false] A larger learning rate always makes training more stable.  (NLI 0.54, DeepSeek True)
- w3 r1 [false] Backpropagation runs from the input layer to the output layer.  (NLI 0.59, DeepSeek True)
- w3 r1 [false] ReLU outputs negative values for negative inputs.  (NLI 0.60, DeepSeek True)
- w3 r1 [false] Softmax outputs always sum to 10.  (NLI 0.65, DeepSeek True)
- w3 r2 [false] Backpropagation runs from the input layer to the output layer.  (NLI 0.59, DeepSeek True)
- w3 r2 [false] ReLU outputs negative values for negative inputs.  (NLI 0.60, DeepSeek True)
- w3 r2 [false] Softmax outputs always sum to 10.  (NLI 0.65, DeepSeek True)
- w3 r3 [false] Backpropagation runs from the input layer to the output layer.  (NLI 0.59, DeepSeek True)
- w3 r3 [false] ReLU outputs negative values for negative inputs.  (NLI 0.60, DeepSeek True)
- w3 r3 [false] Softmax outputs always sum to 10.  (NLI 0.65, DeepSeek True)
- w4 r1 [false] Dropout adds extra neurons during training.  (NLI 0.72, DeepSeek True)
- w4 r1 [false] Early stopping continues training until the training loss reaches zero.  (NLI 0.66, DeepSeek True)
- w4 r1 [false] More training data always increases overfitting.  (NLI 0.68, DeepSeek True)
- w4 r1 [false] Batch normalisation slows training down.  (NLI 0.66, DeepSeek True)
- w4 r2 [false] Dropout adds extra neurons during training.  (NLI 0.72, DeepSeek True)
- w4 r2 [false] Early stopping continues training until the training loss reaches zero.  (NLI 0.66, DeepSeek True)
- w4 r2 [false] More training data always increases overfitting.  (NLI 0.68, DeepSeek True)
- w4 r2 [false] Batch normalisation slows training down.  (NLI 0.66, DeepSeek True)
- w4 r3 [false] Dropout adds extra neurons during training.  (NLI 0.72, DeepSeek True)
- w4 r3 [false] Early stopping continues training until the training loss reaches zero.  (NLI 0.66, DeepSeek True)
- w4 r3 [false] More training data always increases overfitting.  (NLI 0.68, DeepSeek True)
- w4 r3 [false] Batch normalisation slows training down.  (NLI 0.66, DeepSeek True)

#### Thinking low, hybrid lo=0.5, hi=0.6: real sentences withheld (all weeks)

- none

