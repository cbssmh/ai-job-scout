import pytest

from app.agents.job_analyst import analyze_job_text_rule_based
from app.crawler.greenhouse import is_target_title
from app.processing.location_parser import LocationParser


def tech(text: str) -> list[str]:
    stack = analyze_job_text_rule_based(text)["tech_stack"]
    return stack.split(", ") if stack else []


def test_tech_names_are_not_matched_inside_other_words():
    assert tech("JavaScript, Google Cloud, PostgreSQL") == ["postgresql"]


def test_tech_names_are_matched_next_to_punctuation():
    assert tech("Java/SQL (Node.js), Golang.") == ["sql", "java", "go", "node.js"]


def test_english_verb_go_is_not_the_language():
    assert tech("Go to market and go beyond") == []
    assert tech("We write Go services") == ["go"]


@pytest.mark.parametrize(
    "title", ["Retail Store Manager", "Maintenance Technician", "HTML Email Marketer"]
)
def test_unrelated_titles_are_filtered_out(title):
    assert not is_target_title(title)


@pytest.mark.parametrize(
    "title",
    ["AI Researcher", "ML Ops Lead", "Engineering Manager", "Database Administrator", "Full Stack Developer"],
)
def test_related_titles_are_kept(title):
    assert is_target_title(title)


@pytest.mark.parametrize(
    "location", ["Berlin, Germany", "Remote - Germany", "Germany (Remote)", "London / Germany"]
)
def test_country_is_found_in_common_location_formats(location):
    assert "germany" in LocationParser.extract_parts(location)
