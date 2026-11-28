# MotorGuard Stream

Team CFG-93T7 — Configure 2026 (Condense + Bosch MPS), Vehicle Health and Predictive Maintenance track.

MotorGuard Stream converts live motor telemetry into an explainable maintenance decision, showing the health score, the physical signals behind it, and the action an operator should take next.

## Problem

Motor faults often announce themselves in the data before they stop a vehicle or machine: vibration rises, temperature climbs, speed becomes unstable, or current starts to ripple. Raw sensor streams are hard to act on because an operator needs more than a number. They need to know which signal changed, how serious it is, and what to do next.

## Approach

MotorGuard Stream processes telemetry as a stream rather than as a static report:

1. **Telemetry window:** vibration, temperature, current, RPM, and load are grouped into rolling windows.
2. **Physical features:** each window produces vibration mean, RMS and peak; temperature slope and latest temperature; current ripple; RPM stability; and mean load.
3. **Explainable scoring:** named threshold rules add risk points. The output keeps the measured value, threshold, and points for every contributing rule.
4. **Maintenance output:** the operator receives a health score, fault probability, the top three signals, a plain-language explanation, and a specific recommendation.

## Condense streaming design

The project is designed for a Condense/Kafka-style streaming pipeline: telemetry enters as a stream, window features are calculated continuously, the scoring rules evaluate each window, and the result is emitted as a live maintenance alert. In the Configure 2026 Condense workspace, the `MotorGuard_Telemetry_Simulator` connector (Industrial Data Simulator, 2000 ms interval) streams synthetic industrial telemetry to the `motorguard_telemetry` topic, and the `MotorGuard Stream` application applies the same feature and scoring logic as `motorguard_pipeline.py` in this repository.

## Verified demo results

Deterministic synthetic telemetry, last 30 samples of each stream (`demo-results.json`):

| Scenario | Health | Fault probability | Level | Top signals |
| --- | ---: | ---: | --- | --- |
| Normal | 100 | 0.00 | Normal | none |
| Bearing wear | 38 | 0.62 | Intervene | vibration RMS high, vibration peak, temperature slope |
| Imbalance | 50 | 0.50 | Intervene | vibration RMS high, speed unstable |
| Overheating | 50 | 0.50 | Intervene | temperature rising fast, temperature critical |

The normal scenario produces no false alarm. Each fault scenario is caught by the signals that physically match it, and the recommendation changes with the fault pattern.

## Run it

```bash
python3 motorguard_pipeline.py          # readable output for all four scenarios
python3 motorguard_pipeline.py --json   # machine-readable output
python3 -m unittest -v test_motorguard_pipeline
```

The test suite passes 6/6 tests, including the four scenario outcomes, bounded scoring, explanation output, and empty-window rejection.

## Architecture

See `architecture.md` for the streaming architecture diagram and the Condense pipeline layout.

## License

MIT — see `LICENSE`.
