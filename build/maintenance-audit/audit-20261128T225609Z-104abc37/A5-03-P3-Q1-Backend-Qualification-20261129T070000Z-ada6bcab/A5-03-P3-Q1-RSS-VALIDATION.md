# RSS Validation

The process-tree RSS monitor is implemented but not qualified. A 4 MiB child under a 1 MiB cap was attempted, but process spawning failed with `BlockingIOError [Errno 35] Resource temporarily unavailable`. No reliable sustained-RSS or process-tree termination result was obtained.
