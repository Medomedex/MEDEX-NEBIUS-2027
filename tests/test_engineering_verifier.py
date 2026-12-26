import unittest

from unittest.mock import Mock

from core.engineering_verifier import (
    EngineeringVerifier,
    EngineeringVerificationError
)

from core.super_brain import OmegaSuperBrain


class EngineeringTests(unittest.TestCase):

    def setUp(self):

        self.engine = EngineeringVerifier()

    def check(self, formula, values, expected):

        result = self.engine.calculate(
            formula, values
        )

        self.assertAlmostEqual(
            result["value"], expected
        )

    def test_01_ohm_voltage(self):

        self.check(
            "ohm_voltage",
            {"current": 5, "resistance": 10},
            50
        )

    def test_02_electrical_power(self):

        self.check(
            "electrical_power",
            {"voltage": 230, "current": 10},
            2300
        )

    def test_03_force(self):

        self.check(
            "force",
            {"mass": 20, "acceleration": 5},
            100
        )

    def test_04_acceleration(self):

        self.check(
            "acceleration",
            {"force": 100, "mass": 20},
            5
        )

    def test_05_speed(self):

        self.check(
            "speed",
            {"distance": 1000, "time": 100},
            10
        )

    def test_06_distance(self):

        self.check(
            "distance",
            {"speed": 20, "time": 30},
            600
        )

    def test_07_kinetic_energy(self):

        self.check(
            "kinetic_energy",
            {"mass": 10, "speed": 20},
            2000
        )

    def test_08_stress(self):

        self.check(
            "stress",
            {"force": 10000, "area": 0.01},
            1000000
        )

    def test_09_density(self):

        self.check(
            "density",
            {"mass": 1000, "volume": 1},
            1000
        )

    def test_10_pressure(self):

        self.check(
            "pressure",
            {"force": 1000, "area": 0.1},
            10000
        )

    def test_11_torque(self):

        self.check(
            "torque",
            {"force": 100, "lever_arm": 0.5},
            50
        )

    def test_12_speed_conversion(self):

        result = self.engine.convert(
            36, "km/h", "m/s"
        )

        self.assertAlmostEqual(
            result["value"], 10
        )

    def test_13_pressure_conversion(self):

        result = self.engine.convert(
            2, "bar", "Pa"
        )

        self.assertEqual(
            result["value"], 200000
        )

    def test_14_energy_conversion(self):

        result = self.engine.convert(
            1, "kWh", "J"
        )

        self.assertEqual(
            result["value"], 3600000
        )

    def test_15_area_conversion(self):

        result = self.engine.convert(
            10000, "mm2", "m2"
        )

        self.assertAlmostEqual(
            result["value"], 0.01
        )

    def test_16_volume_conversion(self):

        result = self.engine.convert(
            1000, "L", "m3"
        )

        self.assertAlmostEqual(
            result["value"], 1
        )

    def test_17_valid_claim(self):

        result = self.engine.verify(
            "electrical_power",
            {"voltage": 230, "current": 10},
            2300,
            "W"
        )

        self.assertTrue(
            result["numeric_verified"]
        )

    def test_18_wrong_claim(self):

        result = self.engine.verify(
            "electrical_power",
            {"voltage": 230, "current": 10},
            1000,
            "W"
        )

        self.assertFalse(
            result["numeric_verified"]
        )

        self.assertEqual(
            result["expected_value"],
            2300
        )

    def test_19_claim_unit_conversion(self):

        result = self.engine.verify(
            "electrical_power",
            {"voltage": 230, "current": 10},
            2.3,
            "kW"
        )

        self.assertTrue(
            result["numeric_verified"]
        )

    def test_20_dimension_mismatch(self):

        with self.assertRaises(
            EngineeringVerificationError
        ):

            self.engine.convert(
                100, "kg", "W"
            )

    def test_21_zero_division(self):

        with self.assertRaises(
            EngineeringVerificationError
        ):

            self.engine.calculate(
                "speed",
                {"distance": 100, "time": 0}
            )

    def test_22_negative_mass(self):

        with self.assertRaises(
            EngineeringVerificationError
        ):

            self.engine.calculate(
                "force",
                {"mass": -10, "acceleration": 5}
            )

    def test_23_invalid_numeric_values(self):

        for value in (
            True,
            "100",
            float("nan"),
            float("inf"),
            10 ** 400
        ):

            with self.subTest(value=value):

                with self.assertRaises(
                    EngineeringVerificationError
                ):

                    self.engine.number(value)

    def test_24_missing_input(self):

        with self.assertRaises(
            EngineeringVerificationError
        ):

            self.engine.calculate(
                "force",
                {"mass": 10}
            )

    def test_25_unknown_formula(self):

        with self.assertRaises(
            EngineeringVerificationError
        ):

            self.engine.calculate(
                "unknown_formula", {}
            )

    def test_26_excessive_tolerance(self):

        with self.assertRaises(
            EngineeringVerificationError
        ):

            self.engine.verify(
                "force",
                {"mass": 10, "acceleration": 5},
                100,
                "N",
                relative_tolerance=1.0
            )

    def test_27_brain_integration(self):

        adapter = Mock()

        brain = OmegaSuperBrain(adapter)

        result = brain.verify_engineering(
            "force",
            {"mass": 10, "acceleration": 5},
            50,
            "N"
        )

        self.assertTrue(
            result["numeric_verified"]
        )

        adapter.complete.assert_not_called()

    def test_28_no_false_fact_verification(self):

        result = self.engine.verify(
            "force",
            {"mass": 10, "acceleration": 5},
            50,
            "N"
        )

        self.assertTrue(
            result["numeric_verified"]
        )

        self.assertFalse(
            result["fact_verified"]
        )

    def test_29_extra_input_rejected(self):

        with self.assertRaises(
            EngineeringVerificationError
        ):

            self.engine.calculate(
                "force",
                {
                    "mass": 10,
                    "acceleration": 5,
                    "unknown": 1
                }
            )

    def test_30_unknown_unit_rejected(self):

        with self.assertRaises(
            EngineeringVerificationError
        ):

            self.engine.convert(
                100, "unknown", "m"
            )


if __name__ == "__main__":

    unittest.main(verbosity=2)