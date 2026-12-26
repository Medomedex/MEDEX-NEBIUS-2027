from core.engineering_verifier import (
    EngineeringVerifier
)


class ConfidenceEngine:

    VERSION = "1.0.0"

    def __init__(self):

        self.engineering = EngineeringVerifier()

    @staticmethod
    def assessment(
        status,
        evidence,
        limitations,
        numeric_verified=False,
        model_reviewed=False
    ):

        return {
            "status": status,
            "evidence": evidence,
            "limitations": limitations,
            "numeric_verified": numeric_verified,
            "model_reviewed": model_reviewed,
            "fact_verified": False,
            "calibrated_probability": None,
            "engine": "MEDEX_CONFIDENCE_ENGINE",
            "version": ConfidenceEngine.VERSION
        }

    def assess(
        self,
        result,
        council_completed=False
    ):

        if not isinstance(result, dict):

            raise ValueError(
                "INVALID RESULT OBJECT"
            )

        if type(council_completed) is not bool:

            raise ValueError(
                "INVALID COUNCIL STATE"
            )

        answer = result.get("answer")

        if (
            not isinstance(answer, str)
            or not answer.strip()
        ):

            return self.assessment(
                "REJECTED",
                [],
                ["No usable answer"]
            )

        evidence = []
        limitations = []

        if result.get("response_validated") is True:

            evidence.append(
                "API response structure validated"
            )

        if result.get("fallback_used") is True:

            limitations.append(
                "Alternate model was used"
            )

        if result.get("telemetry_saved") is False:

            limitations.append(
                "Performance telemetry unavailable"
            )

        if result.get("finish_reason") not in (
            None, "stop"
        ):

            return self.assessment(
                "REJECTED",
                evidence,
                limitations + [
                    "Incomplete model response"
                ]
            )

        reviewed = (
            council_completed
            and result.get("mode") == "AI_COUNCIL"
            and result.get("stages") == 3
            and isinstance(
                result.get("review"), str
            )
            and bool(
                result["review"].strip()
            )
        )

        if reviewed:

            evidence.append(
                "Multi-model review workflow completed"
            )

            limitations.append(
                "Model agreement is not factual proof"
            )

            return self.assessment(
                "MODEL_REVIEWED",
                evidence,
                limitations,
                model_reviewed=True
            )

        limitations.append(
            "Answer has not been independently verified"
        )

        return self.assessment(
            "UNVERIFIED",
            evidence,
            limitations
        )

    def assess_engineering(
        self,
        formula,
        values,
        claimed_value,
        claimed_unit
    ):

        verification = self.engineering.verify(
            formula,
            values,
            claimed_value,
            claimed_unit
        )

        passed = verification[
            "numeric_verified"
        ]

        if passed:

            assessment = self.assessment(
                "NUMERICALLY_VERIFIED",
                [
                    "Independent deterministic calculation"
                ],
                [
                    "Verification applies to supplied inputs",
                    "Formula suitability is not established"
                ],
                numeric_verified=True
            )

        else:

            assessment = self.assessment(
                "NUMERIC_MISMATCH",
                [
                    "Independent calculation disagrees"
                ],
                [
                    "Claim requires correction"
                ]
            )

        return {
            **verification,
            "confidence": assessment
        }