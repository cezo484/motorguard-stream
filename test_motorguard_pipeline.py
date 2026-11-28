import unittest

from motorguard_pipeline import evaluate_scenario, score_window, window_features


class MotorGuardPipelineTests(unittest.TestCase):
    def test_normal_scenario_has_no_false_alarm(self) -> None:
        result = evaluate_scenario("normal")
        self.assertEqual(result["health_score"], 100)
        self.assertEqual(result["fault_probability"], 0.0)
        self.assertEqual(result["level"], "Normal")
        self.assertEqual(result["top_signals"], [])

    def test_bearing_wear_scenario(self) -> None:
        result = evaluate_scenario("bearing_wear")
        self.assertEqual(result["health_score"], 38)
        self.assertEqual(result["fault_probability"], 0.62)
        self.assertEqual(result["level"], "Intervene")
        self.assertEqual(
            result["top_signals"],
            ["vibration RMS high", "vibration peak", "temperature slope"],
        )
        self.assertIn("bearings", str(result["advice"]))

    def test_imbalance_scenario(self) -> None:
        result = evaluate_scenario("imbalance")
        self.assertEqual(result["health_score"], 50)
        self.assertEqual(result["fault_probability"], 0.5)
        self.assertEqual(result["level"], "Intervene")
        self.assertEqual(
            result["top_signals"], ["vibration RMS high", "speed unstable"]
        )
        self.assertIn("balance", str(result["advice"]))

    def test_overheating_scenario(self) -> None:
        result = evaluate_scenario("overheating")
        self.assertEqual(result["health_score"], 50)
        self.assertEqual(result["fault_probability"], 0.5)
        self.assertEqual(result["level"], "Intervene")
        self.assertEqual(
            result["top_signals"],
            ["temperature rising fast", "temperature critical"],
        )
        self.assertIn("cooling", str(result["advice"]))

    def test_score_is_bounded_and_explained(self) -> None:
        result = score_window(
            {
                "vib_rms": 4.0,
                "vib_peak": 5.0,
                "temp_slope": 0.25,
                "temp_last": 95.0,
                "rpm_stability": 20.0,
                "current_ripple": 2.0,
            }
        )
        self.assertEqual(result["health_score"], 0)
        self.assertEqual(result["fault_probability"], 0.99)
        self.assertEqual(len(result["contributions"]), 3)
        self.assertIn("vibration RMS high (+35", str(result["explanation"]))

    def test_empty_window_is_rejected(self) -> None:
        with self.assertRaises(ValueError):
            window_features([])


if __name__ == "__main__":
    unittest.main()
