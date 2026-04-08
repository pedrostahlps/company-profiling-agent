from urllib.parse import quote_plus

import pandas as pd

# Fallback seniority ranking when Claude doesn't return a pick for a company.
_SENIORITY_KEYWORDS = [
    "cfo", "chief financial", "vp finance", "finance director",
    "head of payments", "head of finance", "head of partnerships", "head of treasury",
    "ceo", "coo", "cto", "cpo", "chief",
    "vp ", "vice president",
    "director",
    "manager",
]


def _seniority_score(position: str) -> int:
    """Lower index = higher priority."""
    p = position.lower()
    for i, kw in enumerate(_SENIORITY_KEYWORDS):
        if kw in p:
            return i
    return len(_SENIORITY_KEYWORDS)


def build_output(
    df: pd.DataFrame,
    scores: dict,
    contact_picks: dict,
    threshold: float = 0.6,
) -> pd.DataFrame:
    """
    Join connections with company scores, pick one best contact per company,
    filter by threshold, and build the output DataFrame.
    """
    df = df.copy()

    def get_score(company: str) -> float:
        entry = scores.get(company)
        return entry["score"] if entry else 0.0

    def get_reason(company: str) -> str:
        entry = scores.get(company)
        return entry["reason"] if entry else ""

    df["match_score"] = df["Company"].apply(get_score)
    df["match_reason"] = df["Company"].apply(get_reason)
    df = df[df["match_score"] >= threshold].copy()

    rows = []
    for company, group in df.groupby("Company"):
        pick = contact_picks.get(company)

        if pick:
            # Match by full name (First + Last)
            group["_full_name"] = (
                group["First Name"].fillna("").str.strip()
                + " "
                + group["Last Name"].fillna("").str.strip()
            ).str.strip()
            matched = group[group["_full_name"].str.lower() == pick["name"].lower()]
            if not matched.empty:
                best_row = matched.iloc[0].copy()
            else:
                # Name didn't match exactly — fall back to seniority
                best_row = _pick_by_seniority(group)
            contact_reason = pick.get("reason", "")
        else:
            best_row = _pick_by_seniority(group)
            contact_reason = ""

        best_row["contact_reason"] = contact_reason
        rows.append(best_row)

    if not rows:
        return pd.DataFrame(columns=[
            "name", "company", "position", "email", "connected_on",
            "match_score", "match_reason", "contact_reason", "linkedin_search_url",
        ])

    result = pd.DataFrame(rows).reset_index(drop=True)

    result["name"] = (
        result["First Name"].fillna("").str.strip()
        + " "
        + result["Last Name"].fillna("").str.strip()
    ).str.strip()

    result["linkedin_search_url"] = result.apply(
        lambda row: (
            "https://www.linkedin.com/search/results/people/?keywords="
            + quote_plus(
                (str(row["First Name"]).strip() + " " + str(row["Last Name"]).strip()).strip()
            )
        ),
        axis=1,
    )

    output = result.rename(
        columns={
            "Company": "company",
            "Position": "position",
            "Email Address": "email",
            "Connected On": "connected_on",
        }
    )[[
        "name", "company", "position", "email", "connected_on",
        "match_score", "match_reason", "contact_reason", "linkedin_search_url",
    ]]

    return output.sort_values("match_score", ascending=False).reset_index(drop=True)


def _pick_by_seniority(group: pd.DataFrame):
    group = group.copy()
    group["_seniority"] = group["Position"].fillna("").apply(_seniority_score)
    return group.sort_values("_seniority").iloc[0]


def write_csv(df: pd.DataFrame, output_path: str) -> None:
    count = len(df)
    df.to_csv(output_path, index=False)
    print(f"Found {count} matches.")
    print(f"Output written to: {output_path}")
