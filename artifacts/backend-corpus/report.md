# Backend corpus report

- Mode: real
- Corpus: pyprove.backend-corpus.v1 (45 cases)
- Backends: crosshair, esbmc, touchstone, nagini
- Runs per case: 2
- Environment: PYTHONHASHSEED=0, TZ=UTC, LC_ALL=C.UTF-8, Python 3.13.13
- Tool versions: crosshair=0.0.119, esbmc=9.0.2, touchstone=1.62.0, nagini=1.3.1

## Status matrix

| Case | Kind | crosshair | esbmc | touchstone | nagini |
| --- | --- | --- | --- | --- | --- |
| positive_double | positive | no_counterexample (ok) | bounded_proved (ok) | proved (ok) | proved (ok) |
| positive_branches | positive | no_counterexample (ok) | bounded_proved (ok) | proved (ok) | proved (ok) |
| positive_multi_clause | positive | no_counterexample (ok) | bounded_proved (ok) | proved (ok) | proved (ok) |
| positive_old | positive | no_counterexample (ok) | bounded_proved (ok) | proved (ok) | proved (ok) |
| positive_division | positive | no_counterexample (ok) | bounded_proved (ok) | proved (ok) | proved (ok) |
| positive_modulo | positive | no_counterexample (ok) | bounded_proved (ok) | proved (ok) | proved (ok) |
| positive_float | positive | no_counterexample (ok) | bounded_proved (ok) | proved (ok) | unsupported (ok) |
| positive_string | positive | no_counterexample (ok) | unsupported (ok) | unsupported (ok) | unsupported (ok) |
| positive_bool | positive | no_counterexample (ok) | bounded_proved (ok) | proved (ok) | proved (ok) |
| positive_abs | positive | no_counterexample (ok) | bounded_proved (ok) | proved (ok) | proved (ok) |
| positive_min_max | positive | no_counterexample (ok) | bounded_proved (ok) | proved (ok) | proved (ok) |
| positive_min_max_arity3 | positive | no_counterexample (ok) | bounded_proved (ok) | proved (ok) | proved (ok) |
| positive_floor_negative_dividend | positive | no_counterexample (ok) | bounded_proved (ok) | proved (ok) | proved (ok) |
| positive_modulo_negative_dividend | positive | no_counterexample (ok) | bounded_proved (ok) | proved (ok) | proved (ok) |
| positive_negative_divisor | positive | no_counterexample (ok) | bounded_proved (ok) | proved (ok) | proved (ok) |
| positive_modulo_negative_divisor | positive | no_counterexample (ok) | bounded_proved (ok) | proved (ok) | proved (ok) |
| positive_variable_divisor_floor | positive | no_counterexample (ok) | bounded_proved (ok) | proved (ok) | proved (ok) |
| positive_variable_divisor_modulo | positive | no_counterexample (ok) | bounded_proved (ok) | proved (ok) | proved (ok) |
| negative_bad | negative | failed (ok) | failed (ok) | failed (ok) | failed (ok) |
| negative_under | negative | failed (ok) | failed (ok) | failed (ok) | failed (ok) |
| negative_old | negative | failed (ok) | failed (ok) | failed (ok) | failed (ok) |
| negative_float | negative | failed (ok) | failed (ok) | failed (ok) | unsupported (ok) |
| negative_negative_divisor | negative | failed (ok) | failed (ok) | failed (ok) | failed (ok) |
| negative_modulo_negative_divisor | negative | failed (ok) | failed (ok) | failed (ok) | failed (ok) |
| negative_variable_divisor_floor | negative | failed (ok) | failed (ok) | failed (ok) | failed (ok) |
| negative_variable_divisor_modulo | negative | failed (ok) | failed (ok) | failed (ok) | failed (ok) |
| negative_min_max_arity3 | negative | failed (ok) | failed (ok) | failed (ok) | failed (ok) |
| out_of_subset_loop | out_of_subset | unsupported (ok) | unsupported (ok) | unsupported (ok) | unsupported (ok) |
| out_of_subset_import | out_of_subset | unsupported (ok) | unsupported (ok) | unsupported (ok) | unsupported (ok) |
| v2_typed_result | positive | no_counterexample (ok) | bounded_proved (ok) | proved (ok) | proved (ok) |
| v2_forall_implies | positive | unsupported (ok) | unsupported (ok) | unsupported (ok) | proved (ok) |
| v2_loop_invariant | positive | unsupported (ok) | unsupported (ok) | unsupported (ok) | proved (ok) |
| v2_class_method | positive | unsupported (ok) | unsupported (ok) | unsupported (ok) | unsupported (ok) |
| v2_struct_return | positive | unsupported (ok) | unsupported (ok) | unsupported (ok) | unsupported (ok) |
| v2_negative_bad | negative | failed (ok) | failed (ok) | failed (ok) | failed (ok) |
| v2_while_variant | positive | unsupported (ok) | unsupported (ok) | unsupported (ok) | unsupported (ok) |
| v2_recursive_variant | positive | unsupported (ok) | unsupported (ok) | unsupported (ok) | unsupported (ok) |
| typed_kernel_clamp_bounds | positive | no_counterexample (ok) | bounded_proved (ok) | proved (ok) | proved (ok) |
| typed_kernel_clamp_bounds_negative | negative | failed (ok) | failed (ok) | failed (ok) | failed (ok) |
| typed_kernel_accumulate_loop | positive | unsupported (ok) | unsupported (ok) | unsupported (ok) | proved (ok) |
| typed_kernel_accumulate_loop_negative | negative | unsupported (ok) | unsupported (ok) | unsupported (ok) | failed (ok) |
| typed_kernel_optional_default_positive | positive | no_counterexample (ok) | unsupported (ok) | unknown (ok) | proved (ok) |
| typed_kernel_optional_default_negative | negative | failed (ok) | unsupported (ok) | unknown (ok) | failed (ok) |
| typed_kernel_string_len_positive | positive | no_counterexample (ok) | unsupported (ok) | unsupported (ok) | unsupported (ok) |
| typed_kernel_string_len_negative | negative | no_counterexample (ok) | unsupported (ok) | unsupported (ok) | unsupported (ok) |

## Invariants

- Observations: 360 (45 cases x 4 backends x 2 runs)
- Status mismatches: 0
- Forbidden proved results: 0
- Witnesses checked in CPython: 14
- Invalid witness replays: 0
- Invalid diagnostic counterexample replays: 0
- Unstable statuses across runs: 0
- Unstable full observations across runs: 0
- Passed: True

## Observed timings

- Run wall time: 923.25s, 870.06s
- Total wall time: 1793.31s
- Within per-run wall threshold: True
- Per-observation timings are host-dependent and stored in timings.json.
