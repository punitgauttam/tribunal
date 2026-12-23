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


# A models config for tests (spec v0.4 §5): v1 on one fake model, v2 on seven distinct fake models.
V2_TEST_MODELS = {
    "jon_snow": "fake/alpha:free", "tyrion_lannister": "fake/bravo:free", "daenerys_targaryen": "fake/charlie:free",
    "grey_worm": "fake/delta:free", "judge_a": "fake/echo:free", "judge_b": "fake/foxtrot:free",
    "judge_c": "fake/golf:free",
}


def models_yaml(v1_model: str = "fake/single:free", v2: dict | None = None) -> str:
    v2 = V2_TEST_MODELS if v2 is None else v2
    lines = ["default_version: v1-single", "versions:", "  v1-single:", '    label: "Version 1"',
             '    description: "One model plays all seven roles."', f'    model: "{v1_model}"',
             "  v2-seven:", '    label: "Version 2"', '    description: "Seven different models, one per role."',
             "    roles:"]
    lines += [f'      {role}: "{model}"' for role, model in v2.items()]
    lines += ["settings:", "  max_retries: 1", "  retry_backoff_seconds: 0"]
    return "\n".join(lines) + "\n"
