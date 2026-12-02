# Several views vs the centre square (dinov2-small-ft-people)

Place-held-out test: 672 photos (known and unknown places). Calibrated on val for 80% right answers.

| Photo type | Preprocessing | Recall@1 | Recall@5 | Right answers | Known answered correctly | Unknown caught |
|---|---|---|---|---|---|---|
| photo | centre | 40.3% | 55.0% | 83.3% | 25.9% | 94.0% |
| photo | views | 41.0% | 55.0% | 82.7% | 25.9% | 94.4% |
| frame | centre | 24.1% | 39.2% | 71.6% | 14.9% | 94.0% |
| frame | views | 25.5% | 39.6% | 77.9% | 12.5% | 96.0% |
| person | centre | 38.0% | 50.7% | 75.0% | 21.9% | 92.7% |
| person | views | 36.8% | 50.7% | 76.2% | 23.3% | 94.0% |
