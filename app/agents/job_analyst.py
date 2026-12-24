import json
import logging
import re
from app.domain.analysis_outcome import (
    ANALYSIS_OUTCOME_DEGRADED_FALLBACK,
    ANALYSIS_OUTCOME_PROVIDER_SUCCESS,
    FALLBACK_SUMMARY_PREFIX,
)
from app.llm.client import LLMClientConfig, get_llm_client_config

logger = logging.getLogger(__name__)

# Known limit: the LLM only sees this many characters of a description, so
# conditions written after it (often visa or language) can be missed.
MAX_LLM_DESCRIPTION_CHARS = 32_000

SYSTEM_PROMPT = """
You are a job posting analysis assistant.

Extract structured information from the job description.

Return ONLY valid JSON with these fields:
- role
- tech_stack
- experience_level
- language_requirement
- visa_sponsorship
- summary

Rules:
- tech_stack must be a comma-separated string, not a list
- experience_level must be a short string
- language_requirement must be a short string
- visa_sponsorship must be a short string such as possible, unknown, unlikely
- summary must be one short sentence
"""


def _create_chat_completion(llm: LLMClientConfig, messages: list[dict[str, str]]):
    return llm.client.chat.completions.create(
        model=llm.model,
        messages=messages,
        temperature=0,
        max_tokens=800,
    )


def _clean_json_text(text: str) -> str:
    text = text.strip()
    if text.startswith("```json"):
        text = text[7:]
    if text.startswith("```"):
        text = text[3:]
    if text.endswith("```"):
        text = text[:-3]
    return text.strip()


def _mentions_tech(tech: str, combined: str, original: str) -> bool:
    if tech == "go":
        # "go" is also an English verb, so require the language's spelling.
        return bool(re.search(r"\bGo\b(?![ -][Tt]o\b)|(?i:\bgolang\b)", original))
    return bool(re.search(rf"(?<![a-z0-9]){re.escape(tech)}(?![a-z0-9])", combined))


def analyze_job_text_rule_based(text: str, title: str = "") -> dict:
    combined = f"{title}\n{text}".lower()

    tech_candidates = [
        "python",
        "fastapi",
        "docker",
        "aws",
        "sql",
        "postgresql",
        "airflow",
        "kubernetes",
        "java",
        "go",
        "scala",
        "spark",
        "react",
        "typescript",
        "node.js",
        "nodejs",
    ]
    original = f"{title}\n{text}"
    found_tech = [
        tech for tech in tech_candidates if _mentions_tech(tech, combined, original)
    ]

    role = "Unknown"
    if "backend" in combined or "api engineer" in combined:
        role = "Backend Engineer"
    elif "frontend" in combined:
        role = "Frontend Engineer"
    elif "full stack" in combined or "fullstack" in combined:
        role = "Full Stack Engineer"
    elif "data engineer" in combined:
        role = "Data Engineer"
    elif "data scientist" in combined:
        role = "Data Scientist"
    elif "machine learning" in combined or "ml engineer" in combined:
        role = "ML Engineer"
    elif "software engineer" in combined:
        role = "Software Engineer"
    elif "android engineer" in combined:
        role = "Android Engineer"
    elif "ios engineer" in combined:
        role = "iOS Engineer"

    experience = "unknown"
    if "7+ years" in combined:
        experience = "7+ years"
    elif "5+ years" in combined:
        experience = "5+ years"
    elif "3+ years" in combined:
        experience = "3+ years"
    elif "2+ years" in combined:
        experience = "2+ years"
    elif "1+ years" in combined:
        experience = "1+ years"

    language = "unknown"
    if "english" in combined:
        language = "English required/preferred"

    visa = "unknown"
    if "visa sponsorship" in combined or "relocation support" in combined:
        visa = "possible"

    summary = (
        f"{FALLBACK_SUMMARY_PREFIX} role={role}, "
        f"tech={', '.join(found_tech)}, "
        f"experience={experience}"
    )

    return {
        "analysis_outcome": ANALYSIS_OUTCOME_DEGRADED_FALLBACK,
        "role": role,
        "tech_stack": ", ".join(found_tech),
        "experience_level": experience,
        "language_requirement": language,
        "visa_sponsorship": visa,
        "summary": summary,
    }


def analyze_job_text(text: str, title: str = "") -> dict:
    if len(text) > MAX_LLM_DESCRIPTION_CHARS:
        logger.warning(
            "description truncated for LLM title=%s length=%s limit=%s",
            title,
            len(text),
            MAX_LLM_DESCRIPTION_CHARS,
        )

    prompt = f"""
Job title:
{title}

Job description:
{text[:MAX_LLM_DESCRIPTION_CHARS]}

Return JSON only.
"""

    llm = get_llm_client_config()

    try:
        response = _create_chat_completion(
            llm,
            messages=[
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt},
            ]
        )

        content = response.choices[0].message.content or ""
        content = _clean_json_text(content)
        data = json.loads(content)
        if not isinstance(data, dict):
            raise ValueError("Provider response must be a JSON object")

        required_fields = {
            "role",
            "tech_stack",
            "experience_level",
            "language_requirement",
            "visa_sponsorship",
            "summary",
        }
        missing_fields = sorted(
            field
            for field in required_fields
            if field not in data or data[field] is None
        )
        if missing_fields:
            raise ValueError(
                "Provider response missing required fields: "
                + ", ".join(missing_fields)
            )

        tech_stack = data.get("tech_stack")
        if isinstance(tech_stack, list):
            tech_stack = ", ".join(str(x) for x in tech_stack)

        return {
            "analysis_outcome": ANALYSIS_OUTCOME_PROVIDER_SUCCESS,
            "role": str(data.get("role", "")) or "Unknown",
            "tech_stack": str(tech_stack or ""),
            "experience_level": str(data.get("experience_level", "")) or "unknown",
            "language_requirement": str(data.get("language_requirement", "")) or "unknown",
            "visa_sponsorship": str(data.get("visa_sponsorship", "")) or "unknown",
            "summary": str(data.get("summary", "")) or "No summary",
        }

    except Exception as e:
        fallback = analyze_job_text_rule_based(text, title)
        fallback["summary"] = (
            f"{fallback['summary']} | "
            f"LLM fallback reason: {type(e).__name__}"
        )
        return fallback
