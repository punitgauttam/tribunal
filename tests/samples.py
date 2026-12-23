"""Valid sample outputs shared by tests."""

import copy


def advocate_output(tag: str = "") -> dict:
    return copy.deepcopy({
        "position": f"The killing was justified because a massacre was foreseeable. {tag}".strip(),
        "argument": [
            {"point": "The threat was real.", "facts": "Fact 2: she burned the city after the bells."},
            {"point": "She announced more wars.", "facts": "Fact 4: the liberation speech."},
            {"point": "Mercy was refused.", "facts": "Fact 5: she refused to spare Tyrion."},
        ],
        "strongest_point_against": {"objection": "There was no trial.", "answer": "No court could hold her."},
        "doubt": "What if she would have listened to Jon over time?",
        "closing": f"Jon chose the lesser betrayal. {tag}".strip(),
    })


def judge_output(verdict: str = "JUSTIFIED", tag: str = "") -> dict:
    return copy.deepcopy({
        "verdict": verdict,
        "main_principle": f"Lawful authority. {tag}".strip(),
        "reasons": [
            {"reason": "The danger was ongoing.", "facts": "Fact 4."},
            {"reason": "No public authority remained.", "facts": "Fact 6."},
        ],
        "strongest_objection": {"objection": "He acted privately.", "answer": "Institutions had collapsed."},
        "doubt": "That she would not have stopped on her own.",
    })


# A valid pasted charge sheet for a case that has no folder (spec §3).
NEW_SHEET = """# Charge sheet — TRB-XY-002: A new case

| Field | Case record |
|---|---|
| Case ID | TRB-XY-002 |
| Question | Was the decision justified? |
| Allowed verdicts | `JUSTIFIED` or `NOT JUSTIFIED` |

## Agreed factual record

1. Something happened.
2. Something else happened.

## Open questions

- **Necessity:** Was there another way?
"""
