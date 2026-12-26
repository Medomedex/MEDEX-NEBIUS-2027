import json

from core.super_brain import OmegaSuperBrain
from tests.test_omega import MockAdapter


def main():

    brain = OmegaSuperBrain(MockAdapter())

    question = "Calculate engineering stress"

    result = brain.ask(
        question,
        council_enabled=True
    )

    print("MEDEX OMEGA SUPER BRAIN")
    print("MODE: OFFLINE SIMULATION")
    print("EXTERNAL API CALLS: 0")

    print(json.dumps(
        result,
        indent=2,
        ensure_ascii=True
    ))


if __name__ == "__main__":
    main()