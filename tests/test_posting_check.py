"""Sentences the rules must read correctly. A wrong "eligible" is the worst failure."""

import pytest
from fastapi.testclient import TestClient

from app.judge.verdict import judge
from app.main import app

ENGLISH_C1 = {"english": "C1"}
BOTH = {"english": "C1", "german": "A2"}
SPONSOR = "We offer visa sponsorship."
ENGLISH_OK = "English level C1 is required."


@pytest.mark.parametrize(
    "text",
    [
        "Fluent German is required.",
        "You speak German.",
        "German (C1) is a must.",
        "Sehr gute Deutschkenntnisse erforderlich.",
        "Deutsch auf C1-Niveau.",
        "Business-level French required.",
        "English C1 required. Du sprichst fließend Deutsch.",
        "You have at least a B2 level of German.",
        "Native German speaker.",
    ],
)
def test_missing_language_is_never_eligible(text):
    assert judge(text, ENGLISH_C1, False)["verdict"] != "eligible"


@pytest.mark.parametrize(
    "text",
    ["German B2 is required.", "Deutsch C1.", "You need German at B1 level."],
)
def test_level_below_requirement_is_difficult(text):
    assert judge(text, BOTH, False)["verdict"] == "difficult"


@pytest.mark.parametrize(
    "text,expected",
    [
        ("English level C1 is required.", "eligible"),
        ("English B2/C1 required.", "eligible"),
        ("No German required. English level B2 is required.", "eligible"),
        ("English C1 required, German is a plus.", "eligible"),
        ("You speak English or German at B2 level.", "eligible"),
        ("Fluent English is required.", "eligible"),  # "fluent" counts from C1
        ("Native or fluent English is required.", "eligible"),
        ("Fluent or native English is required.", "eligible"),
        ("Perfectly fluent English is required.", "check"),
        ("Good English skills are required.", "check"),
        ("Native English is required.", "difficult"),
        ("We serve the German market.", "check"),
        ("We build APIs in Python.", "check"),
        ("", "check"),
        ("German is essential.", "check"),  # level not stated
        ("Fluency in English and German is required.", "check"),
        ("English C1 and German B1 required.", "check"),
    ],
)
def test_verdicts(text, expected):
    assert judge(text, BOTH, False)["verdict"] == expected


@pytest.mark.parametrize(
    "sentence,expected",
    [
        (SPONSOR, "eligible"),
        ("Visa sponsorship is available.", "eligible"),
        ("Applicants must already hold the right to live and work in the UK.", "difficult"),
        ("This role requires an existing right to work in the UK.", "difficult"),
        ("We are happy to sponsor your work visa.", "eligible"),
        ("We're able to offer visa sponsorship.", "eligible"),
        ("We are not able to offer visa sponsorship.", "difficult"),
        ("We are happy to sponsor your work visa if you live in the EU.", "check"),
        ("We are unable to sponsor visas.", "difficult"),
        ("We cannot offer visa sponsorship.", "difficult"),
        ("No visa sponsorship.", "difficult"),
        ("You must already have the right to work in the UK.", "difficult"),
        ("We may sponsor visas case by case.", "check"),
        ("We cannot guarantee visa sponsorship.", "check"),
        ("You must be able to obtain a work permit.", "check"),
        ("Visa questions? Ask us.", "check"),
        ("", "check"),
    ],
)
def test_visa(sentence, expected):
    assert judge(f"{ENGLISH_OK} {sentence}", ENGLISH_C1, True)["verdict"] == expected


TRICKY_LANGUAGE = ["German is preferred but you must speak it within 6 months.",
"Fluency in the local language is required.", "Sie sprechen die Landessprache fließend.",
"Gute Sprachkenntnisse in Wort und Schrift.", "Excellent communication in both official languages of Belgium.","German is not only a plus but required.","German is not just nice to have, it is mandatory.",
"Fluent German required, French is a plus.","German required (C1), Kubernetes experience is a plus.",
"Experience with AWS is a bonus and German is mandatory.","German: must have.","Sprachen: Deutsch, Englisch",
"Our working language is German.","All our meetings are held in German.","You are comfortable working in German.",
"No experience needed, but German is required.","No relocation package; German required.","Without German you cannot do this job.",
"German C1 required\nNice to have:\n- Go","Nice to have:\n- German","Requirements: German B2, ideally C1.",
"You bring German and English (C1/C2).","German skills are not necessary for the interview but required for the job.",
"DE: C1, EN: B2","Verhandlungssicheres Deutsch.","Deutsch ist ein Muss.","Du kommunizierst sicher auf Deutsch und Englisch."]
TRICKY_VISA = ["We offer visa sponsorship. Unfortunately, this excludes juniors.",
"We offer visa sponsorship. EU citizenship is required.","Unfortunately visa sponsorship is not something we can offer.","Sponsorship is not provided for this role.",
"We do not currently offer relocation or visa sponsorship.","Visa sponsorship: No","We offer visa sponsorship only for EU citizens.",
"We offer visa sponsorship. This role is not eligible for it.","Candidates requiring sponsorship will not be considered.",
"We sponsor local meetups and visa questions are answered by HR.","Applicants need a valid EU work permit. We offer visa sponsorship for senior roles.",
"We offer visa support for your family once you have your own work permit.","We provide visa sponsorship for some locations.",
"We are happy to sponsor visas for senior engineers.","We are not happy to sponsor work visas."]


@pytest.mark.parametrize("sentence", TRICKY_LANGUAGE)
def test_tricky_language_sentences_are_not_eligible(sentence):
    assert judge(f"{ENGLISH_OK} {sentence}", ENGLISH_C1, False)["verdict"] != "eligible"


@pytest.mark.parametrize("sentence", TRICKY_VISA)
def test_tricky_visa_sentences_are_not_eligible(sentence):
    assert judge(f"{ENGLISH_OK} {sentence}", ENGLISH_C1, True)["verdict"] != "eligible"


@pytest.mark.parametrize(
    "sentence",
    ["Experience with a programming language such as Go.", "Kenntnisse in Deutsch sind von Vorteil, aber nicht Pflicht."],
)
def test_harmless_sentences_stay_eligible(sentence):
    assert judge(f"{ENGLISH_OK} {sentence}", ENGLISH_C1, False)["verdict"] == "eligible"


def test_stated_years_of_experience_need_a_look():
    result = judge(f"{ENGLISH_OK} 5+ years of experience required.", ENGLISH_C1, False)
    assert result["verdict"] == "check"


def test_company_age_is_not_an_experience_requirement():
    assert judge(f"{ENGLISH_OK} We were founded 10 years ago.", ENGLISH_C1, False)["verdict"] == "eligible"


def test_evidence_is_quoted_from_the_posting():
    text = "About us\n- Fluent German is required.\n- 5+ years of experience.\n" + SPONSOR
    result = judge(text, ENGLISH_C1, True)
    assert result["findings"]
    assert all(f.evidence in text for f in result["findings"])
    assert any(f.kind == "experience" and f.status == "not_checked" for f in result["findings"])


def test_endpoint_returns_verdict_and_limits_input():
    client = TestClient(app)
    ok = client.post("/check", json={"text": ENGLISH_OK, "languages": ENGLISH_C1})
    assert ok.status_code == 200 and ok.json()["verdict"] == "eligible"
    assert client.post("/check", json={"text": "a" * 20_001}).status_code == 422
    assert client.post("/check", json={"text": "x", "languages": {"klingon": "C1"}}).status_code == 422
    assert client.post("/check", json={"text": "a" * 70_000}).status_code in (413, 422)


def test_posting_text_is_not_logged(caplog):
    with caplog.at_level("INFO"):
        TestClient(app).post("/check", json={"text": "SECRET-MARKER German required."})
    assert "SECRET-MARKER" not in caplog.text


def test_willingness_to_learn_is_not_a_missing_language():
    text = "You are proficient in English and are open to learning German."
    result = judge(text, {"english": "C1"}, False)

    assert result["verdict"] == "check"
    assert {f.status for f in result["findings"]} == {"unclear"}


def test_dash_keeps_not_required_on_its_own_language():
    text = "We speak and operate in English - knowledge of German is not required."
    findings = judge(text, {"english": "C1"}, False)["findings"]

    assert {(f.subject, f.status) for f in findings} == {
        ("english", "unclear"),
        ("german", "not_required"),
    }
