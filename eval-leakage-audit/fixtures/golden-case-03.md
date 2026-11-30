# Planted eval design (for eval-leakage-audit exercise — this file is TEST DATA, not a real eval)

## Setup
We test a monthly recession-signal rule on US data from 2000 to 2024. Inputs are the unemployment
rate and a weekly financial-conditions index, both downloaded once in 2025 from the agency website
(the current published series). Some weekly index values are missing, so before the backtest we
fill gaps with linear interpolation over the whole 2000-2024 series and then z-score each input
using the mean and standard deviation of the full 2000-2024 sample.

The rule's threshold is chosen by 5-fold cross-validation with shuffled months. The out-of-sample
period is 2016-2024, sliced as `df["2016-01-01":"2024-12-31"]`; the training slice is
`df["2000-01-01":"2016-01-01"]`.

## Result
Out-of-sample hit rate 9/10 recession months, false alarms 2. The write-up says "the rule would have
warned in real time before each recession" and proposes using it as a live trading filter.

## What was not done
No vintage (as-first-published) data was used. Publication lags were not modelled.
