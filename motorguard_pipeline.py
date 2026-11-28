"""MotorGuard Stream local pipeline.

The module mirrors the streaming design used for the Configure 2026 demo:
synthetic motor telemetry is grouped into windows, each window is converted
into physical features, and a transparent threshold model produces a health
score, a fault probability, the strongest contributing signals, and a
maintenance recommendation.

The scoring model is deliberately readable. Every point in the risk score
comes from a named rule with the measured feature value and its threshold, so
an operator can see why an alert fired instead of receiving an unexplained
black-box score.
"""

from __future__ import annotations

import json
import math
import random
import statistics
from dataclasses import dataclass
from typing import Iterable, Mapping, Sequence


SCENARIOS = ("normal", "bearing_wear", "imbalance", "overheating")


@dataclass(frozen=True)
class Contribution:
    """One scored rule that contributed to the window risk."""

    signal: str
    points: float
    detail: str
    family: str

    def as_dict(self) -> dict[str, object]:
        return {
            "signal": self.signal,
            "points": self.points,
            "detail": self.detail,
            "family": self.family,
        }


def generate_telemetry(
    scenario: str = "normal", samples: int = 120, seed: int = 7
) -> list[dict[str, float | int]]:
    """Generate deterministic synthetic telemetry for one demo scenario."""
    if scenario not in SCENARIOS:
        raise ValueError(f"Unknown scenario: {scenario!r}")
    if samples <= 0:
        raise ValueError("samples must be positive")

    rng = random.Random(seed)
    rows: list[dict[str, float | int]] = []

    for t in range(samples):
        vibration = 1.2 + 0.15 * math.sin(t / 9) + rng.gauss(0, 0.08)
        temperature = 62 + 0.02 * t + rng.gauss(0, 0.3)
        current = 18 + 0.4 * math.sin(t / 14) + rng.gauss(0, 0.25)
        rpm = 1480 + rng.gauss(0, 4)
        load = 0.62 + 0.03 * math.sin(t / 20)

        if scenario == "bearing_wear":
            vibration += 0.03 * t + (0.9 if t % 17 == 0 else 0)
            temperature += 0.06 * t
        elif scenario == "imbalance":
            vibration += 1.6 * abs(math.sin(t / 3))
            rpm += 18 * math.sin(t / 3)
        elif scenario == "overheating":
            temperature += 0.22 * t
            current += 0.05 * t

        rows.append(
            {
                "t": t,
                "vibration": round(vibration, 3),
                "temperature": round(temperature, 2),
                "current": round(current, 2),
                "rpm": round(rpm, 1),
                "load": round(load, 3),
            }
        )

    return rows


def _series(rows: Sequence[Mapping[str, float | int]], key: str) -> list[float]:
    values: list[float] = []
    for row in rows:
        if key not in row:
            raise ValueError(f"Telemetry row is missing {key!r}")
        values.append(float(row[key]))
    return values


def _linear_slope(values: Sequence[float]) -> float:
    """Least-squares slope per sample; less noisy than an endpoint slope."""
    if len(values) < 2:
        return 0.0
    x_mean = (len(values) - 1) / 2
    y_mean = statistics.mean(values)
    denominator = sum((x - x_mean) ** 2 for x in range(len(values)))
    if denominator == 0:
        return 0.0
    numerator = sum(
        (x - x_mean) * (y - y_mean) for x, y in enumerate(values)
    )
    return numerator / denominator


def window_features(
    rows: Sequence[Mapping[str, float | int]],
) -> dict[str, float]:
    """Compute the physical window features used by the scoring rules."""
    if not rows:
        raise ValueError("A telemetry window must contain at least one row")

    vibration = _series(rows, "vibration")
    temperature = _series(rows, "temperature")
    current = _series(rows, "current")
    rpm = _series(rows, "rpm")
    load = _series(rows, "load")

    return {
        "vib_mean": round(statistics.mean(vibration), 3),
        "vib_rms": round(
            math.sqrt(statistics.mean(value * value for value in vibration)), 3
        ),
        "vib_peak": round(max(vibration), 3),
        "temp_slope": round(_linear_slope(temperature), 4),
        "temp_last": temperature[-1],
        "current_ripple": round(statistics.pstdev(current), 3),
        "rpm_stability": round(statistics.pstdev(rpm), 2),
        "load_mean": round(statistics.mean(load), 3),
    }


def _contributions(features: Mapping[str, float]) -> list[Contribution]:
    contributions: list[Contribution] = []

    vib_rms = features["vib_rms"]
    if vib_rms > 2.0:
        contributions.append(
            Contribution(
                "vibration RMS high",
                35,
                f"RMS {vib_rms:.3f} > 2.000",
                "vibration",
            )
        )
    elif vib_rms > 1.5:
        contributions.append(
            Contribution(
                "vibration RMS rising",
                15,
                f"RMS {vib_rms:.3f} > 1.500",
                "vibration",
            )
        )

    vib_peak = features["vib_peak"]
    if vib_peak > 3.5:
        contributions.append(
            Contribution(
                "vibration peak",
                15,
                f"peak {vib_peak:.3f} > 3.500",
                "vibration",
            )
        )

    temp_slope = features["temp_slope"]
    if temp_slope > 0.15:
        contributions.append(
            Contribution(
                "temperature rising fast",
                30,
                f"slope {temp_slope:.4f} C/sample > 0.1500",
                "temperature",
            )
        )
    elif temp_slope > 0.05:
        contributions.append(
            Contribution(
                "temperature slope",
                12,
                f"slope {temp_slope:.4f} C/sample > 0.0500",
                "temperature",
            )
        )

    temp_last = features["temp_last"]
    if temp_last > 85:
        contributions.append(
            Contribution(
                "temperature critical",
                20,
                f"last temperature {temp_last:.2f} C > 85.00 C",
                "temperature",
            )
        )

    rpm_stability = features["rpm_stability"]
    if rpm_stability > 10:
        contributions.append(
            Contribution(
                "speed unstable",
                15,
                f"RPM spread {rpm_stability:.2f} > 10.00",
                "speed",
            )
        )

    current_ripple = features["current_ripple"]
    if current_ripple > 1.2:
        contributions.append(
            Contribution(
                "current ripple",
                10,
                f"current spread {current_ripple:.3f} A > 1.200 A",
                "current",
            )
        )

    return sorted(contributions, key=lambda item: item.points, reverse=True)


def _recommendation(level: str, contributions: Sequence[Contribution]) -> str:
    if level == "Normal":
        return "Stay on the planned maintenance schedule."

    signals = {item.signal for item in contributions}
    families = {item.family for item in contributions}

    if level == "Watch":
        if "temperature" in families:
            return "Plan a cooling, fan, and temperature-sensor check."
        if "speed" in families:
            return "Plan a balance, coupling, and speed-control check."
        if "vibration" in families:
            return "Plan a bearing and mounting inspection."
        return "Inspect the motor at the next planned stop."

    # Intervene: tailor the action to the physical pattern, not one generic fix.
    if "temperature critical" in signals or "temperature rising fast" in signals:
        return (
            "Reduce load now, check cooling and airflow, and schedule a stop "
            "before the next run."
        )
    if "speed unstable" in signals:
        return (
            "Reduce load, inspect balance and coupling alignment, and schedule "
            "a controlled stop."
        )
    if "vibration peak" in signals:
        return (
            "Reduce load, inspect the bearings and mounts, and schedule a "
            "controlled stop."
        )
    if "current ripple" in signals:
        return (
            "Reduce load, inspect the drive and electrical connections, and "
            "schedule a controlled stop."
        )
    return "Reduce load and schedule a controlled stop for inspection."


def score_window(features: Mapping[str, float]) -> dict[str, object]:
    """Score one feature window and explain the result."""
    contributions = _contributions(features)
    risk_points = sum(item.points for item in contributions)
    bounded_risk = min(100.0, max(0.0, risk_points))

    if risk_points >= 50:
        level = "Intervene"
    elif risk_points >= 20:
        level = "Watch"
    else:
        level = "Normal"

    top = contributions[:3]
    if top:
        explanation = "; ".join(
            f"{item.signal} (+{item.points:g}: {item.detail})" for item in top
        )
    else:
        explanation = "No scoring rule fired in this window."

    return {
        "health_score": round(100 - bounded_risk),
        "fault_probability": round(min(0.99, bounded_risk / 100), 2),
        "risk_points": risk_points,
        "level": level,
        "top_signals": [item.signal for item in top],
        "contributions": [item.as_dict() for item in top],
        "explanation": explanation,
        "advice": _recommendation(level, contributions),
    }


def evaluate_scenario(
    scenario: str, window_size: int = 30, samples: int = 120, seed: int = 7
) -> dict[str, object]:
    """Run one scenario through generation, features, and scoring."""
    if window_size <= 0:
        raise ValueError("window_size must be positive")
    rows = generate_telemetry(scenario, samples=samples, seed=seed)
    features = window_features(rows[-window_size:])
    result = score_window(features)
    return {"scenario": scenario, "features": features, **result}


def format_result(result: Mapping[str, object]) -> str:
    """Format one result for a readable terminal demo."""
    features = result["features"]
    assert isinstance(features, Mapping)
    signals = result["top_signals"]
    assert isinstance(signals, list)
    signal_text = ", ".join(str(signal) for signal in signals) or "none"

    return "\n".join(
        [
            f"Scenario: {result['scenario']}",
            (
                "Features: "
                f"vib_rms={features['vib_rms']:.3f} "
                f"vib_peak={features['vib_peak']:.3f} "
                f"temp_slope={features['temp_slope']:.4f} "
                f"temp_last={features['temp_last']:.2f}C "
                f"rpm_spread={features['rpm_stability']:.2f} "
                f"current_ripple={features['current_ripple']:.3f}A"
            ),
            (
                f"Health: {result['health_score']}  "
                f"Fault probability: {float(result['fault_probability']):.2f}  "
                f"Level: {result['level']}"
            ),
            f"Top signals: {signal_text}",
            f"Why: {result['explanation']}",
            f"Recommendation: {result['advice']}",
        ]
    )


def run_demo(scenarios: Iterable[str] = SCENARIOS) -> list[dict[str, object]]:
    return [evaluate_scenario(scenario) for scenario in scenarios]


if __name__ == "__main__":
    import argparse

    parser = argparse.ArgumentParser(description="Run the MotorGuard demo")
    parser.add_argument(
        "--json", action="store_true", help="Print machine-readable JSON"
    )
    args = parser.parse_args()

    results = run_demo()
    if args.json:
        print(json.dumps(results, indent=2))
    else:
        for index, result in enumerate(results):
            if index:
                print()
            print(format_result(result))
