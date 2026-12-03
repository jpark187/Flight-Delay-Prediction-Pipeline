| run | min_instances | p50_ms | p95_ms | p99_ms | first_request_ms | cold_starts | instances_used | errors | idle_cost_per_month_usd |
|---|---|---|---|---|---|---|---|---|---|
| min0 | 0 | 1967 | 6380 | 8237 | 6350 | 3 | 3 | 0 | 0.0 |
| min2 | 2 | 1974 | 4136 | 5115 | 3138 | 1 | 2 | 0 | 19.71 |

Idle cost: each minimum instance (1 vCPU, 0.5 GiB) waiting all month costs $9.86 at the request-based idle rate; serving time is billed at the active rate either way.
