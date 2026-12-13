# BMS Diagnostic Test Automation (Robot Framework + Python + CAN)

A personal practice project: automating EOL-style diagnostic and commissioning
checks for a Battery Management System ECU, using Robot Framework on top of a
Python keyword library that speaks UDS over CAN.

## 1. The scenario (the problem this solves)

During BMS commissioning, the same diagnostic checks are run by hand for every
software release: read the ECU identification, switch sessions, unlock security
access, write the over-temperature threshold, read it back, and confirm the right
DTC is set when the cell temperature goes over the threshold. Doing this by hand is
slow, hard to repeat exactly, and leaves no standard report.

**Goal:** turn those checks into automated tests that:
- read like the requirement spec, so a reviewer who doesn't code can follow them
- run against a **simulated ECU** (no hardware needed) or a real ECU (change the interface)
- produce an HTML report and log for every run
- run automatically on every commit (GitHub Actions)

## 2. Architecture (layers)

```
 tests/*.robot              Test cases, written like the spec (what to check)
      │
 resources/common.resource  Business keywords: "Enter Extended Session And Unlock"
      │
 libraries/UdsKeywords.py   Python: UDS framing, seed/key, NRC checks (how)
      │
 python-can  ── CAN bus ──  sim/ecu_simulator.py  (or a real ECU via socketcan/Vector)
```

`testdata/bms_variant_A.py` holds the expected values (SW version, limits,
DTC codes). Running against another variant means swapping this file, not
changing the tests.

## 3. Test coverage

| Suite | What it checks | Tags |
|---|---|---|
| 01 Sessions & identification | default/extended session, SW version DID F195, invalid DID → NRC 0x31, unsupported service → NRC 0x11, tester present | smoke, negative |
| 02 Threshold commissioning | cell-temp plausibility, default threshold, write denied without security (NRC 0x33) or in the wrong session (NRC 0x7F), out-of-range value rejected (NRC 0x31), write + read-back after unlock, wrong key (NRC 0x35) | regression, security, boundary |
| 03 Fault & DTC handling | inject over-temperature → DTC set; DTC can't be cleared while the fault is active; clears once the fault is gone | regression, fault-injection |

Every feature gets a positive test and at least one negative test.

## 4. UDS services used

| SID | Service | Used for |
|---|---|---|
| 0x10 | DiagnosticSessionControl | default (01) / extended (03) |
| 0x11 | ECUReset | known state before each test |
| 0x22 / 0x2E | Read / WriteDataByIdentifier | F186 session, F195 SW version, 4A01 cell temp, 4B10 threshold |
| 0x27 | SecurityAccess | seed (01) / key (02) |
| 0x19 / 0x14 | ReadDTCInformation / ClearDTC | fault verification |
| 0x3E | TesterPresent | keep the session alive |

## 5. Run it

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt

robot -V testdata/bms_variant_A.py --outputdir results tests            # everything
robot -V testdata/bms_variant_A.py --include smoke --outputdir results tests
robot -V testdata/bms_variant_A.py --exclude fault-injection --outputdir results tests
```
Open `results/report.html` and `results/log.html` (the log shows every TX/RX frame).

Against real hardware on Linux (not needed for practice):
```bash
robot -V testdata/bms_variant_A.py -v INTERFACE:socketcan -v CHANNEL:can0 -v USE_SIMULATOR:False tests
```
(Fault-injection tests need the simulator; exclude them on real hardware.)

## 6. Known limits / next steps (good interview talking points)

- Single-frame only (payloads of 7 bytes or less). Next step: ISO-TP multi-frame (e.g. the `can-isotp` package) to read the VIN (F190, 17 bytes).
- No handling yet for NRC 0x78 (responsePending). Add a retry loop that respects P2*.
- The seed/key algorithm is a toy XOR. A real one comes from the OEM security DLL or algorithm spec.
- Parse DIDs from the CDD/ODX instead of hard-coding them in test data.
- A `Listener` or `--rerunfailed` for flaky-run analysis; pabot to run suites in parallel.
