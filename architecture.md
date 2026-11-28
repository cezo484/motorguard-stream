# MotorGuard Stream — Architecture

## Streaming architecture

```mermaid
flowchart LR
    A[Motor telemetry<br/>vibration, temperature,<br/>current, RPM, load] --> B[Condense / Kafka stream<br/>topic: motorguard_telemetry]
    B --> C[Rolling window<br/>last 30 samples]
    C --> D[Physical features<br/>vibration mean/RMS/peak,<br/>temperature slope, current ripple,<br/>RPM stability, mean load]
    D --> E[Explainable scoring rules<br/>named thresholds,<br/>measured value + points kept]
    E --> F[Maintenance output<br/>health score, fault probability,<br/>top 3 signals, explanation,<br/>recommendation]
```

## Condense pipeline layout (Configure 2026 workspace)

- Workspace: Configure 2026 hackathon workspace on Condense (Sandbox environment, southasia).
- Source connector: `MotorGuard_Telemetry_Simulator` — Industrial Data Simulator, 2000 ms interval, output topic `motorguard_telemetry`.
- Application: `MotorGuard Stream` — applies the window feature extraction and explainable scoring rules implemented in `motorguard_pipeline.py` in this repository.
- Output: per-window health score (0-100), fault probability, risk level (Normal / Watch / Intervene), top three contributing signals with measured values and thresholds, and a fault-pattern-specific maintenance recommendation.

## How judges can access the Condense pipeline

The pipeline runs in the Configure 2026 Condense Sandbox workspace assigned to team CFG-93T7. Organizers and judges with access to that Sandbox environment can open the workspace, find the `MotorGuard_Telemetry_Simulator` connector (output topic `motorguard_telemetry`) and the `MotorGuard Stream` application, and watch the telemetry stream and scored window output in the connector logs. The same feature and scoring logic is fully reproducible from this repository: `python3 motorguard_pipeline.py` prints the scored output for all four scenarios, and `demo-results.json` holds the verified machine-readable results.
