from scout.graph.nodes.clarify import parse_answers
from scout.graph.nodes.intake import apply_guards
from scout.schemas import ClarifyingQuestion, HiringRequest, IntakeAssessment

Q1 = ClarifyingQuestion(id="q1", question="Which engineer?", options=[])
Q2 = ClarifyingQuestion(id="q2", question="Which city?", options=[])


def req(**overrides) -> HiringRequest:
    base = dict(
        role="Data Analyst",
        location="Bangalore",
        country_code="in",
        seniority=None,
        work_mode=None,
        currency=None,
    )
    return HiringRequest(**{**base, **overrides})


def assess(clear: bool, questions=()) -> IntakeAssessment:
    return IntakeAssessment(
        is_clear=clear, ambiguities=[], questions=list(questions), assumptions=[]
    )


def test_parse_answers_accepts_all_resume_shapes():
    questions = [Q1, Q2]
    expected = {"q1": "Software", "q2": "Austin"}
    assert parse_answers({"answers": expected}, questions) == expected
    assert parse_answers(expected, questions) == expected
    assert parse_answers(["Software", "Austin"], questions) == expected


def test_parse_answers_marks_missing_as_no_answer():
    assert parse_answers({"answers": {"q1": "  "}}, [Q1, Q2]) == {
        "q1": "(no answer)",
        "q2": "(no answer)",
    }
    assert parse_answers(None, [Q1]) == {"q1": "(no answer)"}


def test_guard_sets_local_currency_assumption():
    request, assessment = apply_guards(req(), assess(True), rounds_remaining=2)
    assert request.currency == "INR"
    assert any("INR" in a for a in assessment.assumptions)


def test_guard_forces_question_when_location_missing():
    request, assessment = apply_guards(
        req(location="", country_code=None), assess(True), rounds_remaining=2
    )
    assert not assessment.is_clear
    assert assessment.questions and "location" in assessment.questions[0].question


def test_guard_proceeds_when_unclear_but_nothing_to_ask():
    _, assessment = apply_guards(req(), assess(False), rounds_remaining=2)
    assert assessment.is_clear


def test_guard_caps_questions_at_three():
    many = [ClarifyingQuestion(id=f"q{i}", question="?", options=[]) for i in range(5)]
    _, assessment = apply_guards(req(), assess(False, many), rounds_remaining=2)
    assert len(assessment.questions) == 3
