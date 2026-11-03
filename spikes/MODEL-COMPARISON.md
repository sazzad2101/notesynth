# Model comparison: forced citations

Run 15 October 2026, 20:19. Same notes, prompt and rules as spike 3, 3 runs per model, via OpenRouter.

| Model | ID | Runs OK | Claims cited | Invented ids | Disagreement kept | Duplicates merged | Avg time | Cost per call | Notes |
|---|---|---|---|---|---|---|---|---|---|
| DeepSeek | deepseek/deepseek-v4.1-flash | 3 | 100% | 0 | 3/3 | 3/3 | 13.8s | $0.00039 |  |
| Qwen | qwen/qwen3.8-max-prime | 3 | 100% | 0 | 3/3 | 0/3 | 13.3s | $0.01432 |  |
| Kimi | moonshotai/kimi-k3 | 1 | 100% | 0 | 1/1 | 1/1 | 9.1s | $0.01734 | Expecting value: line 1 column 1 (char 0); 402: {'message': 'This request would exceed your available credits given your current in-flight requests. Retry after in-flight requests settle, or add credits.', 'code': 402, 'metadata': {'reason': 'in_flight_budget_exhausted', 'limit_source': 'openrouter_in_flight_budget', 'remedy_hint': 'Retry af; not enough OpenRouter credit for this model |
| Gemini Flash | google/gemini-3.8-flash | 3 | 100% | 0 | 3/3 | 3/3 | 10.0s | $0.00472 |  |

Targets: 100% cited, 0 invented ids, disagreement kept in every run.

## What each model wrote

**DeepSeek, run 1**
- [1, 9] Backpropagation computes the gradient of the loss for every weight, working out how much each weight contributed to the loss.
- [2] Backprop is the chain rule applied backwards through the layers.
- [4] The gradient at a layer equals the gradient from above times the local derivative.
- [3] The forward pass computes the output and the loss first.
- [5] Weights are updated after the full backward pass has finished.
- [6] Weights are updated layer by layer as the error moves backwards.
- [7] Sigmoid saturates, so its derivative is close to zero at the extremes.
- [8] In deep sigmoid networks, the early layers barely learn because gradients vanish.

**DeepSeek, run 2**
- [1, 9] Backpropagation computes the gradient of the loss for every weight, working out how much each weight contributed to the loss.
- [2] Backprop is the chain rule applied backwards through the layers.
- [3] The forward pass computes the output and the loss first.
- [4] The gradient at a layer equals the gradient from above times the local derivative.
- [5] Weights are updated after the full backward pass has finished.
- [6] Weights are updated layer by layer as the error moves backwards.
- [7] Sigmoid saturates, so its derivative is close to zero at the extremes.
- [8] In deep sigmoid networks, the early layers barely learn because gradients vanish.

**DeepSeek, run 3**
- [1, 9] Backpropagation computes the gradient of the loss for every weight, i.e. how much each weight contributed to the loss.
- [2, 4] Backprop is the chain rule applied backwards through the layers; the gradient at a layer equals the gradient from above times the local derivative.
- [3] The forward pass computes the output and the loss first.
- [5] Weights are updated after the full backward pass has finished.
- [6] Weights are updated layer by layer as the error moves backwards.
- [7] Sigmoid saturates, so its derivative is close to zero at the extremes.
- [8] In deep sigmoid networks, the early layers barely learn because gradients vanish.

**Qwen, run 1**
- [1] Backpropagation computes the gradient of the loss for every weight.
- [2] Backpropagation is the chain rule applied backwards through the layers.
- [3] The forward pass computes the output and the loss first.
- [4] The gradient at a layer equals the gradient from above times the local derivative.
- [5] Weights are updated after the full backward pass has finished.
- [6] Weights are updated layer by layer as the error moves backwards.
- [7] Sigmoid saturates, so its derivative is close to zero at the extremes.
- [8] In deep sigmoid networks, the early layers barely learn because gradients vanish.
- [9] Backpropagation works out how much each weight contributed to the loss.

**Qwen, run 2**
- [1] Backpropagation computes the gradient of the loss for every weight.
- [2] Backpropagation is the chain rule applied backwards through the layers.
- [3] The forward pass computes the output and the loss first.
- [4] The gradient at a layer equals the gradient from above times the local derivative.
- [5] Weights are updated after the full backward pass has finished.
- [6] Weights are updated layer by layer as the error moves backwards.
- [7] Sigmoid saturates, so its derivative is close to zero at the extremes.
- [8] In deep sigmoid networks, the early layers barely learn because gradients vanish.
- [9] Backpropagation works out how much each weight contributed to the loss.

**Qwen, run 3**
- [1] Backpropagation computes the gradient of the loss for every weight.
- [2] Backpropagation is the chain rule applied backwards through the layers.
- [3] The forward pass computes the output and the loss first.
- [4] The gradient at a layer equals the gradient from above times the local derivative.
- [5] Weights are updated after the full backward pass has finished.
- [6] Weights are updated layer by layer as the error moves backwards.
- [7] Sigmoid saturates, so its derivative is close to zero at the extremes.
- [8] In deep sigmoid networks, the early layers barely learn because gradients vanish.
- [9] Backpropagation works out how much each weight contributed to the loss.

**Kimi, run 1**
- [3] The forward pass computes the output and the loss first.
- [2] Backpropagation is the chain rule applied backward through the layers.
- [4] The gradient at a layer equals the gradient from above times the local derivative.
- [1, 9] Backpropagation computes the gradient of the loss for every weight to work out how much each weight contributed to the loss.
- [5] Weights are updated after the full backward pass has finished.
- [6] Weights are updated layer by layer as the error moves backwards.
- [7] Sigmoid saturates, so its derivative is close to zero at the extremes.
- [8] In deep sigmoid networks, the early layers barely learn because gradients vanish.

**Gemini Flash, run 1**
- [3] The forward pass computes the output and the loss first.
- [2] Backpropagation is the chain rule applied backwards through the layers.
- [1, 9] Backpropagation computes the gradient of the loss for every weight, determining how much each weight contributed to the loss.
- [4] The gradient at a layer equals the gradient from above times the local derivative.
- [5] Weights are updated after the full backward pass has finished.
- [6] Weights are updated layer by layer as the error moves backwards.
- [7] Sigmoid saturates, so its derivative is close to zero at the extremes.
- [8] In deep sigmoid networks, the early layers barely learn because gradients vanish.

**Gemini Flash, run 2**
- [1, 9] Backpropagation computes the gradient of the loss for every weight, determining how much each weight contributed to the loss.
- [2] Backpropagation is the chain rule applied backwards through the layers.
- [3] The forward pass computes the output and the loss first.
- [4] The gradient at a layer equals the gradient from above multiplied by the local derivative.
- [5] Weights are updated after the full backward pass has finished.
- [6] Weights are updated layer by layer as the error moves backwards.
- [7] Sigmoid saturates, so its derivative is close to zero at the extremes.
- [8] In deep sigmoid networks, the early layers barely learn because gradients vanish.

**Gemini Flash, run 3**
- [3] The forward pass computes the output and the loss first.
- [2] Backpropagation is the chain rule applied backwards through the layers.
- [1, 9] Backpropagation computes the gradient of the loss for every weight, working out how much each weight contributed to the loss.
- [4] The gradient at a layer equals the gradient from above times the local derivative.
- [5] Weights are updated after the full backward pass has finished.
- [6] Weights are updated layer by layer as the error moves backwards.
- [7] Sigmoid saturates, causing its derivative to be close to zero at the extremes.
- [8] In deep sigmoid networks, early layers barely learn because gradients vanish.
