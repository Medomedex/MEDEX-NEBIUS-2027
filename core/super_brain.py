from core.model_router import IntelligentRouter
from core.ai_council import AICouncil
from core.fallback_engine import IntelligentFallback
from core.performance_monitor import MonitoredAdapter
from core.engineering_verifier import EngineeringVerifier
from core.confidence_engine import ConfidenceEngine
from core.audit_logger import AuditedAdapter


class OmegaSuperBrain:

    def __init__(
        self,
        adapter,
        performance_monitor=None,
        audit_logger=None
    ):

        if performance_monitor is not None:

            adapter = MonitoredAdapter(
                adapter, performance_monitor
            )

        self.audit_logger = audit_logger

        if audit_logger is not None:

            adapter = AuditedAdapter(
                adapter, audit_logger
            )

        self.adapter = adapter
        self.fallback = IntelligentFallback(adapter)
        self.router = IntelligentRouter()
        self.engineering = EngineeringVerifier()
        self.confidence = ConfidenceEngine()
        self.council = AICouncil(adapter)

    def verify_engineering(
        self,
        formula,
        values,
        claimed_value,
        claimed_unit
    ):

        result = self.confidence.assess_engineering(
            formula,
            values,
            claimed_value,
            claimed_unit
        )

        if self.audit_logger is not None:

            self.audit_logger.record(
                "ENGINEERING_CHECK",
                "PASS" if result["numeric_verified"] else "FAIL"
            )

        return result

    def ask(
        self,
        question,
        council_enabled=False,
        *,
        max_tokens=None,
        routing_question=None
    ):

        if max_tokens is not None:

            if (
                type(max_tokens) is not int
                or not 1 <= max_tokens <= 512
            ):
                raise ValueError("INVALID TOKEN LIMIT")

        if council_enabled and (
            max_tokens is not None
            or routing_question is not None
        ):
            raise ValueError("SINGLE MODEL OPTIONS REQUIRED")

        route = self.router.route(
            question if routing_question is None
            else routing_question
        )

        options = (
            {} if max_tokens is None
            else {"max_tokens": max_tokens}
        )
        council_completed = False

        if (
            council_enabled and
            route["council_recommended"]
        ):
            result = self.council.solve(question)
            council_completed = True
        else:
            result = self.fallback.complete(
                model=route["model"],
                prompt=question,
                **options
            )

            result["mode"] = "SINGLE_MODEL"
            result["fact_verified"] = False

        if (
            self.audit_logger is not None
            and result.get("fallback_used") is True
        ):

            try:

                self.audit_logger.record(
                    "FALLBACK_USED",
                    "SUCCESS",
                    model=result.get("model")
                )

            except Exception:

                result["audit_saved"] = False

        result["routing"] = route

        result["confidence"] = self.confidence.assess(
            result,
            council_completed=council_completed
        )

        result["fact_verified"] = False

        return result

    def research_with_evidence(
        self,
        question,
        research_engine,
        max_results=5,
        claim=""
    ):
        from core.research_engine import ResearchEngine

        if not isinstance(research_engine, ResearchEngine):
            raise TypeError("INVALID RESEARCH ENGINE")

        if not isinstance(question, str) or not question.strip():
            raise ValueError("INVALID RESEARCH QUESTION")

        if not isinstance(claim, str):
            raise ValueError("INVALID RESEARCH CLAIM")

        report = research_engine.research_verified(
            question,
            max_results=max_results,
            claim=claim
        )

        if not isinstance(report, dict):
            raise RuntimeError("INVALID RESEARCH REPORT")

        context = report.get("context")
        evidence = report.get("evidence")

        if not isinstance(context, dict):
            raise RuntimeError("INVALID RESEARCH CONTEXT")

        if not isinstance(evidence, dict):
            raise RuntimeError("INVALID RESEARCH EVIDENCE")

        if (
            report.get("fact_verified") is not False
            or context.get("fact_verified") is not False
            or context.get("automatic_tool_execution") is not False
            or context.get("source_content_trusted") is not False
            or evidence.get("verified") is not False
        ):
            raise RuntimeError("RESEARCH SAFETY POLICY VIOLATION")

        return {
            **report,
            "brain": "MEDEX OMEGA SUPER BRAIN",
            "brain_integration_version": "04.4",
            "mode": "RESEARCH",
            "ai_reasoning_performed": False,
            "ai_answer_generated": False,
            "fact_verified": False
        }
