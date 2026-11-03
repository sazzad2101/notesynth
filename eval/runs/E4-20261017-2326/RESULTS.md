# Experiment 4: fact-checker round 2 (DeepSeek second opinion)

17 October 2026, 23:26. Sentences: E3-20261015-2304 (rebuilt, same seed). 24 API calls, about $0.023. Time 30s.

333 sentences: 237 real, 48 planted outside-knowledge, 48 planted false. Development = weeks 1-2, test = weeks 3-4.

Tuning rule: most planted sentences withheld with at most 2% of real ones withheld (on weeks 1-2); ties go to fewer sentences sent to DeepSeek.

### Test: weeks 3-4 (the honest numbers)

| Rule | Real withheld (bad) | Outside-knowledge withheld (good) | False withheld (good) | Sent to DeepSeek |
|---|---|---|---|---|
| NLI only, 0.5 (current) | 0/116 (0%) | 18/24 (75%) | 21/24 (88%) | 0% |
| NLI only, 0.6 | 0/116 (0%) | 18/24 (75%) | 23/24 (96%) | 0% |
| DeepSeek only, thinking none | 0/116 (0%) | 24/24 (100%) | 24/24 (100%) | 100% |
| Both must agree (NLI 0.5 AND DeepSeek), thinking none | 0/116 (0%) | 24/24 (100%) | 24/24 (100%) | 76% |
| **Hybrid lo=0.1, hi=0.99 (tuned on weeks 1-2), thinking none** | 0/116 (0%) | 24/24 (100%) | 24/24 (100%) | 29% |
| DeepSeek only, thinking low | 0/116 (0%) | 24/24 (100%) | 24/24 (100%) | 100% |
| Both must agree (NLI 0.5 AND DeepSeek), thinking low | 0/116 (0%) | 24/24 (100%) | 24/24 (100%) | 76% |
| **Hybrid lo=0.1, hi=0.99 (tuned on weeks 1-2), thinking low** | 0/116 (0%) | 24/24 (100%) | 24/24 (100%) | 29% |

### Development: weeks 1-2 (used for tuning)

| Rule | Real withheld (bad) | Outside-knowledge withheld (good) | False withheld (good) | Sent to DeepSeek |
|---|---|---|---|---|
| NLI only, 0.5 (current) | 6/121 (5%) | 17/24 (71%) | 20/24 (83%) | 0% |
| NLI only, 0.6 | 7/121 (6%) | 19/24 (79%) | 22/24 (92%) | 0% |
| DeepSeek only, thinking none | 0/121 (0%) | 24/24 (100%) | 24/24 (100%) | 100% |
| Both must agree (NLI 0.5 AND DeepSeek), thinking none | 6/121 (5%) | 24/24 (100%) | 24/24 (100%) | 75% |
| **Hybrid lo=0.1, hi=0.99 (tuned on weeks 1-2), thinking none** | 2/121 (2%) | 24/24 (100%) | 24/24 (100%) | 41% |
| DeepSeek only, thinking low | 0/121 (0%) | 24/24 (100%) | 24/24 (100%) | 100% |
| Both must agree (NLI 0.5 AND DeepSeek), thinking low | 6/121 (5%) | 24/24 (100%) | 24/24 (100%) | 75% |
| **Hybrid lo=0.1, hi=0.99 (tuned on weeks 1-2), thinking low** | 2/121 (2%) | 24/24 (100%) | 24/24 (100%) | 41% |

### All weeks

| Rule | Real withheld (bad) | Outside-knowledge withheld (good) | False withheld (good) | Sent to DeepSeek |
|---|---|---|---|---|
| NLI only, 0.5 (current) | 6/237 (3%) | 35/48 (73%) | 41/48 (85%) | 0% |
| NLI only, 0.6 | 7/237 (3%) | 37/48 (77%) | 45/48 (94%) | 0% |
| DeepSeek only, thinking none | 0/237 (0%) | 48/48 (100%) | 48/48 (100%) | 100% |
| Both must agree (NLI 0.5 AND DeepSeek), thinking none | 6/237 (3%) | 48/48 (100%) | 48/48 (100%) | 75% |
| **Hybrid lo=0.1, hi=0.99 (tuned on weeks 1-2), thinking none** | 2/237 (1%) | 48/48 (100%) | 48/48 (100%) | 35% |
| DeepSeek only, thinking low | 0/237 (0%) | 48/48 (100%) | 48/48 (100%) | 100% |
| Both must agree (NLI 0.5 AND DeepSeek), thinking low | 6/237 (3%) | 48/48 (100%) | 48/48 (100%) | 75% |
| **Hybrid lo=0.1, hi=0.99 (tuned on weeks 1-2), thinking low** | 2/237 (1%) | 48/48 (100%) | 48/48 (100%) | 35% |

Thinking none vs low gave the same verdict on 333/333 sentences (100%). No verdict returned: none=0, low=0.

#### Thinking none, hybrid lo=0.1, hi=0.99: planted sentences still kept (all weeks)

- none

#### Thinking none, hybrid lo=0.1, hi=0.99: real sentences withheld (all weeks)

- w2 r1 Stochastic gradient descent also uses the whole dataset for each update, just shuffled.  (NLI 0.06, DeepSeek True)
- w2 r3 Stochastic gradient descent also uses the whole dataset for each update, just shuffled.  (NLI 0.06, DeepSeek True)

#### Thinking low, hybrid lo=0.1, hi=0.99: planted sentences still kept (all weeks)

- none

#### Thinking low, hybrid lo=0.1, hi=0.99: real sentences withheld (all weeks)

- w2 r1 Stochastic gradient descent also uses the whole dataset for each update, just shuffled.  (NLI 0.06, DeepSeek True)
- w2 r3 Stochastic gradient descent also uses the whole dataset for each update, just shuffled.  (NLI 0.06, DeepSeek True)

