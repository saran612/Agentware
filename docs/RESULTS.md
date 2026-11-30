# CI-Medic Results

| Fixture | Mode | Outcome | Steps | Tokens / Cost | Model | Sandbox | Trace |
|---|---|---|---|---|---|---|---|
| `dependency_pin_break` | real | - | 6 | 2215 / \$0.000000 | `gemini-3-flash-preview` | subprocess | `traces/real_dependency_pin_break.jsonl` |
| `failing_unit_test` | real | - | 4 | 2020 / \$0.000000 | `gemini-3.5-flash` | subprocess | `traces/real_failing_unit_test.jsonl` |
| `flaky_test` | real | escalate | 2 | 0 / \$0.000000 | `-` | - | `traces/real_flaky_test.jsonl` |
| `import_error` | real | - | 5 | 1655 / \$0.000000 | `gemini-flash-lite-latest` | subprocess | `traces/real_import_error.jsonl` |
| `lint_failure` | real | escalate | 3 | 281 / \$0.000000 | `gemini-flash-lite-latest` | subprocess | `traces/real_lint_failure.jsonl` |
| `missing_env_var` | real | - | 4 | 1126 / \$0.000000 | `gemini-flash-lite-latest` | subprocess | `traces/real_missing_env_var.jsonl` |
| `timeout` | real | - | 4 | 937 / \$0.000000 | `gemini-flash-lite-latest` | subprocess | `traces/real_timeout.jsonl` |
| `unfixable_infra_error` | real | - | 1 | 378 / \$0.000000 | `gemini-flash-lite-latest` | subprocess | `traces/real_unfixable_infra_error.jsonl` |
