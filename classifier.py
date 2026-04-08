import json
import os
import sys

import anthropic

BATCH_SIZE = 20
CONTACT_BATCH_SIZE = 10
MODEL = "claude-opus-4-5"

CLASSIFY_SYSTEM_PROMPT = (
    "You are a B2B sales analyst. Given a list of companies and an Ideal Customer Profile (ICP), "
    "score each company on how well it matches the ICP. Use these score bands:\n"
    "  0.9–1.0: clear match on all ICP dimensions\n"
    "  0.7–0.89: matches sector and business model, size uncertain\n"
    "  0.5–0.69: partial match, one dimension off\n"
    "  below 0.5: not a match\n"
    "Use the listed employee roles as additional signals to infer the company's sector and stage "
    "when the company name alone is ambiguous.\n"
    "Respond ONLY with a valid JSON array — no markdown, no explanation, no extra text.\n"
    'Format: [{"company": "...", "score": 0.85, "reason": "one-line reason"}]'
)

CONTACT_SYSTEM_PROMPT = (
    "You are a B2B sales analyst. For each company, pick the single best person to contact "
    "given the ICP. Prioritize finance and payments decision-makers in this order:\n"
    "  1. CFO, Chief Financial Officer, VP Finance, Finance Director\n"
    "  2. Head of Payments, Head of Finance, Head of Partnerships, Head of Treasury\n"
    "  3. Other C-level (CEO, COO, CTO, CPO) or VP/Director roles\n"
    "  4. Manager-level roles\n"
    "  5. Any other role\n"
    "Respond ONLY with a valid JSON array — no markdown, no explanation, no extra text.\n"
    'Format: [{"company": "...", "best_name": "...", "best_position": "...", "reason": "one-line reason"}]'
)


def _build_classify_prompt(
    batch: list[str],
    company_titles: dict[str, list[str]],
    sector: str,
    model: str,
    size: str,
) -> str:
    icp_lines = []
    if sector:
        icp_lines.append(f"- Sector: {sector}")
    if model:
        icp_lines.append(f"- Business model: {model}")
    if size:
        icp_lines.append(f"- Company size (employees): {size}")

    icp_block = "\n".join(icp_lines) if icp_lines else "- No specific filters"

    company_lines = []
    for company in batch:
        titles = company_titles.get(company, [])
        if titles:
            roles_str = ", ".join(titles[:8])  # cap to avoid bloated prompts
            company_lines.append(f"- {company} (roles seen: {roles_str})")
        else:
            company_lines.append(f"- {company}")

    return (
        f"ICP criteria:\n{icp_block}\n\n"
        f"Companies to evaluate:\n" + "\n".join(company_lines) + "\n\n"
        "Return a JSON array with one object per company, scored 0.0–1.0."
    )


def _build_contact_prompt(batch_companies: dict[str, list[dict]], icp: dict) -> str:
    icp_lines = []
    if icp.get("sector"):
        icp_lines.append(f"- Sector: {icp['sector']}")
    if icp.get("model"):
        icp_lines.append(f"- Business model: {icp['model']}")
    if icp.get("size"):
        icp_lines.append(f"- Company size: {icp['size']}")

    icp_block = "\n".join(icp_lines) if icp_lines else "- No specific filters"

    blocks = []
    for company, people in batch_companies.items():
        people_lines = "\n".join(
            f"    - {p['name']} ({p['position']})" for p in people
        )
        blocks.append(f"  Company: {company}\n  Contacts:\n{people_lines}")

    return (
        f"ICP criteria:\n{icp_block}\n\n"
        "For each company below, pick the single best contact:\n\n"
        + "\n\n".join(blocks)
    )


def _call_claude(client: anthropic.Anthropic, system: str, user: str, batch_label: str) -> list:
    response = client.messages.create(
        model=MODEL,
        max_tokens=2048,
        system=system,
        messages=[{"role": "user", "content": user}],
    )

    raw = response.content[0].text.strip()

    if raw.startswith("```"):
        raw = raw.split("```")[1]
        if raw.startswith("json"):
            raw = raw[4:]
        raw = raw.strip()

    try:
        return json.loads(raw)
    except json.JSONDecodeError as e:
        print(f"Warning: Could not parse JSON from {batch_label}: {e}", file=sys.stderr)
        print(f"Raw response: {raw[:500]}", file=sys.stderr)
        return []


def classify_companies(
    companies: list[str],
    company_titles: dict[str, list[str]],
    sector: str,
    model: str,
    size: str,
) -> dict[str, dict]:
    """
    Classify companies against the ICP. Returns {company: {"score": float, "reason": str}}.
    """
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("Error: ANTHROPIC_API_KEY environment variable is not set.", file=sys.stderr)
        sys.exit(1)

    client = anthropic.Anthropic(api_key=api_key)
    unique_companies = list(dict.fromkeys(companies))
    results: dict[str, dict] = {}

    batches = [unique_companies[i : i + BATCH_SIZE] for i in range(0, len(unique_companies), BATCH_SIZE)]

    for batch_num, batch in enumerate(batches, start=1):
        print(f"Classifying {len(batch)} companies (batch {batch_num}/{len(batches)})...")
        prompt = _build_classify_prompt(batch, company_titles, sector, model, size)
        parsed = _call_claude(client, CLASSIFY_SYSTEM_PROMPT, prompt, f"classification batch {batch_num}")

        for item in parsed:
            company = item.get("company", "").strip()
            score = float(item.get("score", 0.0))
            reason = item.get("reason", "")
            if company:
                results[company] = {"score": score, "reason": reason}

    return results


def select_best_contacts(
    company_people: dict[str, list[dict]],
    icp: dict,
) -> dict[str, dict]:
    """
    For each matched company, pick the single best person to contact.

    company_people: {company: [{"name": str, "position": str}, ...]}
    icp: {"sector": str, "model": str, "size": str}
    Returns: {company: {"name": str, "position": str, "reason": str}}
    """
    api_key = os.environ.get("ANTHROPIC_API_KEY")
    if not api_key:
        print("Error: ANTHROPIC_API_KEY environment variable is not set.", file=sys.stderr)
        sys.exit(1)

    client = anthropic.Anthropic(api_key=api_key)
    results: dict[str, dict] = {}

    company_list = list(company_people.items())
    batches = [
        dict(company_list[i : i + CONTACT_BATCH_SIZE])
        for i in range(0, len(company_list), CONTACT_BATCH_SIZE)
    ]

    total = len(company_list)
    print(f"Selecting best contact for {total} companies...")

    for batch_num, batch in enumerate(batches, start=1):
        prompt = _build_contact_prompt(batch, icp)
        parsed = _call_claude(client, CONTACT_SYSTEM_PROMPT, prompt, f"contact selection batch {batch_num}")

        for item in parsed:
            company = item.get("company", "").strip()
            name = item.get("best_name", "").strip()
            position = item.get("best_position", "").strip()
            reason = item.get("reason", "").strip()
            if company and name:
                results[company] = {"name": name, "position": position, "reason": reason}

    return results
