import math


class EngineeringVerificationError(ValueError):
    pass


class EngineeringVerifier:

    VERSION = "1.0.0"

    FORMULAS = {
        "ohm_voltage": (
            ("current", "resistance"),
            "V"
        ),
        "electrical_power": (
            ("voltage", "current"),
            "W"
        ),
        "force": (
            ("mass", "acceleration"),
            "N"
        ),
        "acceleration": (
            ("force", "mass"),
            "m/s2"
        ),
        "speed": (
            ("distance", "time"),
            "m/s"
        ),
        "distance": (
            ("speed", "time"),
            "m"
        ),
        "kinetic_energy": (
            ("mass", "speed"),
            "J"
        ),
        "stress": (
            ("force", "area"),
            "Pa"
        ),
        "density": (
            ("mass", "volume"),
            "kg/m3"
        ),
        "pressure": (
            ("force", "area"),
            "Pa"
        ),
        "torque": (
            ("force", "lever_arm"),
            "N*m"
        )
    }

    UNITS = {
        "mm": ("length", 0.001),
        "cm": ("length", 0.01),
        "m": ("length", 1.0),
        "km": ("length", 1000.0),

        "g": ("mass", 0.001),
        "kg": ("mass", 1.0),
        "t": ("mass", 1000.0),

        "s": ("time", 1.0),
        "min": ("time", 60.0),
        "h": ("time", 3600.0),

        "m/s": ("speed", 1.0),
        "km/h": ("speed", 1.0 / 3.6),

        "Pa": ("pressure", 1.0),
        "kPa": ("pressure", 1000.0),
        "MPa": ("pressure", 1000000.0),
        "bar": ("pressure", 100000.0),

        "W": ("power", 1.0),
        "kW": ("power", 1000.0),
        "MW": ("power", 1000000.0),

        "N": ("force", 1.0),
        "kN": ("force", 1000.0),

        "J": ("energy", 1.0),
        "kJ": ("energy", 1000.0),
        "Wh": ("energy", 3600.0),
        "kWh": ("energy", 3600000.0),

        "mm2": ("area", 0.000001),
        "cm2": ("area", 0.0001),
        "m2": ("area", 1.0),

        "L": ("volume", 0.001),
        "m3": ("volume", 1.0)
    }

    @staticmethod
    def number(value):

        if type(value) not in (int, float):
            raise EngineeringVerificationError(
                "INVALID NUMERIC VALUE"
            )

        try:
            value = float(value)

        except (OverflowError, ValueError):

            raise EngineeringVerificationError(
                "NUMERIC RANGE EXCEEDED"
            ) from None

        if (
            not math.isfinite(value)
            or abs(value) > 1e100
        ):
            raise EngineeringVerificationError(
                "INVALID NUMERIC RANGE"
            )

        return value

    @staticmethod
    def positive(value):

        if value <= 0:

            raise EngineeringVerificationError(
                "VALUE MUST BE POSITIVE"
            )

        return value

    @staticmethod
    def nonnegative(value):

        if value < 0:

            raise EngineeringVerificationError(
                "NEGATIVE PHYSICAL MAGNITUDE"
            )

        return value

    def calculate(self, formula, values):

        if (
            not isinstance(formula, str)
            or formula not in self.FORMULAS
        ):
            raise EngineeringVerificationError(
                "UNSUPPORTED FORMULA"
            )

        if not isinstance(values, dict):

            raise EngineeringVerificationError(
                "INVALID INPUT OBJECT"
            )

        required, unit = self.FORMULAS[formula]

        if set(values) != set(required):

            raise EngineeringVerificationError(
                "INPUT PARAMETERS MISMATCH"
            )

        a, b = [
            self.number(values[key])
            for key in required
        ]

        if formula == "ohm_voltage":

            result = a * self.nonnegative(b)

        elif formula == "electrical_power":

            result = a * b

        elif formula == "force":

            result = self.nonnegative(a) * b

        elif formula == "acceleration":

            result = a / self.positive(b)

        elif formula == "speed":

            result = (
                self.nonnegative(a) /
                self.positive(b)
            )

        elif formula == "distance":

            result = (
                self.nonnegative(a) *
                self.nonnegative(b)
            )

        elif formula == "kinetic_energy":

            result = (
                0.5 *
                self.nonnegative(a) *
                self.nonnegative(b) ** 2
            )

        elif formula == "density":

            result = (
                self.nonnegative(a) /
                self.positive(b)
            )

        elif formula in ("stress", "pressure"):

            result = a / self.positive(b)

        elif formula == "torque":

            result = a * self.nonnegative(b)

        else:

            raise EngineeringVerificationError(
                "FORMULA NOT IMPLEMENTED"
            )

        result = self.number(result)

        return {
            "formula": formula,
            "value": result,
            "unit": unit,
            "engine": "MEDEX_ENGINEERING_VERIFIER",
            "version": self.VERSION
        }

    def convert(self, value, source, target):

        value = self.number(value)

        if (
            not isinstance(source, str)
            or not isinstance(target, str)
            or source not in self.UNITS
            or target not in self.UNITS
        ):

            raise EngineeringVerificationError(
                "UNSUPPORTED UNIT"
            )

        source_dimension, source_factor = (
            self.UNITS[source]
        )

        target_dimension, target_factor = (
            self.UNITS[target]
        )

        if source_dimension != target_dimension:

            raise EngineeringVerificationError(
                "UNIT DIMENSION MISMATCH"
            )

        result = self.number(
            value * source_factor / target_factor
        )

        return {
            "value": result,
            "unit": target,
            "source_unit": source,
            "dimension": source_dimension
        }

    def verify(
        self,
        formula,
        values,
        claimed_value,
        claimed_unit,
        relative_tolerance=1e-6,
        absolute_tolerance=1e-9
    ):

        expected = self.calculate(
            formula, values
        )

        claimed_value = self.number(
            claimed_value
        )

        relative_tolerance = self.number(
            relative_tolerance
        )

        absolute_tolerance = self.number(
            absolute_tolerance
        )

        if not 0 <= relative_tolerance <= 0.01:

            raise EngineeringVerificationError(
                "INVALID RELATIVE TOLERANCE"
            )

        if not 0 <= absolute_tolerance <= 0.01:

            raise EngineeringVerificationError(
                "INVALID ABSOLUTE TOLERANCE"
            )

        if claimed_unit != expected["unit"]:

            claimed_si = self.convert(
                claimed_value,
                claimed_unit,
                expected["unit"]
            )["value"]

        else:

            claimed_si = claimed_value

        verified = math.isclose(
            claimed_si,
            expected["value"],
            rel_tol=relative_tolerance,
            abs_tol=absolute_tolerance
        )

        return {
            "formula": formula,
            "expected_value": expected["value"],
            "claimed_value": claimed_si,
            "unit": expected["unit"],
            "absolute_error": abs(
                claimed_si - expected["value"]
            ),
            "numeric_verified": verified,
            "verification_status": (
                "PASS" if verified else "FAIL"
            ),
            "fact_verified": False,
            "engine": expected["engine"]
        }