# RSS Validation

The process-tree sampler uses `ps -axo pid=,ppid=,rss=` and accumulates RSS for descendants. The synthetic tests passed normal, timeout, and 4 MiB allocation under a 1 MiB cap.

This validates a process-tree RSS mechanism for harmless children. It does not validate a real solver process or native memory limit.
