from integrations.nebius import MODELS


class IntelligentRouter:

    ADVANCED_WORDS = (
        "engineering",
        "inzenjering",
        "calculate",
        "izracunaj",
        "equation",
        "jednacina",
        "integral",
        "derivative",
        "simulation",
        "simulacija",
        "debug",
        "python",
        "prove",
        "mathematics",
        "matematika",
    )

    def route(self, question):

        if not isinstance(question, str):
            raise ValueError("Question must be text")

        if not question.strip():
            raise ValueError("Empty question")

        normalized = question.lower()

        normalized = normalized.translate(
            str.maketrans({
                "\u010d": "c",
                "\u0107": "c",
                "\u017e": "z",
                "\u0161": "s",
                "\u0111": "d"
            })
        )

        advanced = (
            len(question) > 500 or
            any(
                word in normalized
                for word in self.ADVANCED_WORDS
            )
        )

        category = "reasoning" if advanced else "fast"

        return {
            "category": category,
            "model": MODELS[category],
            "council_recommended": advanced,
            "provider": "Nebius Token Factory"
        }