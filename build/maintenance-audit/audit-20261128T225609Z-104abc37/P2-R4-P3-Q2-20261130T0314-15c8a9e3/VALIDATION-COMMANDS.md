# Exact Validation Commands

The commands below are the successful final validation invocations. Python
tests ran with bytecode generation disabled. The official verifier test used
the recorded pyutils 0.2.0 environment.

```sh
cd /Users/amirpartovi/Desktop/Codes/cgshop2027-p2-r2-scaling
PYTHONDONTWRITEBYTECODE=1 python3 tests/test_rooted_flow.py -v
```

```sh
cd /Users/amirpartovi/Desktop/Codes/cgshop2027-p2-r2-scaling
PYTHONDONTWRITEBYTECODE=1 \
PYTHONPATH=/Users/amirpartovi/Desktop/Codes/cgshop2027-p2-r2-scaling \
/tmp/cgshop2027-p2r3-venv-eff4c65a/bin/python \
tests/test_rooted_flow_official.py -v
```

```sh
cmake -S /Users/amirpartovi/Desktop/Codes/cgshop2027-p2-r2-scaling \
  -B /tmp/cgshop2027-p2r4-ctest-20261130-0314-15c8a9e3 \
  -DPython3_EXECUTABLE=/tmp/cgshop2027-p2r3-venv-eff4c65a/bin/python
```

```sh
PYTHONPATH=/Users/amirpartovi/Desktop/Codes/cgshop2027-p2-r2-scaling \
ctest --test-dir /tmp/cgshop2027-p2r4-ctest-20261130-0314-15c8a9e3 \
  --output-on-failure \
  -R '^(rooted_flow|rooted_flow_official_verifier)$'
```

The exact KONT compile/run commands, environment, timeout, memory cap,
resource record, and output are retained in `logs/kont-native-init.log`.
