import pandas as pd


def load_connections(path: str) -> pd.DataFrame:
    """
    Read and clean a LinkedIn Connections.csv export.

    LinkedIn prepends a few lines of boilerplate before the actual CSV header.
    We scan for the row containing 'First Name' to find where the data starts.
    """
    with open(path, encoding="utf-8-sig") as f:
        lines = f.readlines()

    header_row = None
    for i, line in enumerate(lines):
        if "First Name" in line:
            header_row = i
            break

    if header_row is None:
        raise ValueError(
            "Could not find a header row containing 'First Name' in the CSV. "
            "Make sure you exported Connections.csv from LinkedIn."
        )

    df = pd.read_csv(path, skiprows=header_row, skip_blank_lines=True)
    df.columns = [c.strip() for c in df.columns]

    required = ["First Name", "Last Name", "Email Address", "Company", "Position", "Connected On"]
    missing = [c for c in required if c not in df.columns]
    if missing:
        raise ValueError(f"Missing expected columns: {missing}. Found: {list(df.columns)}")

    df = df[required].copy()
    df["Company"] = df["Company"].astype(str).str.strip()
    df = df[df["Company"].notna() & (df["Company"] != "") & (df["Company"] != "nan")]
    df = df.reset_index(drop=True)

    return df


def build_company_titles(df: pd.DataFrame) -> dict[str, list[str]]:
    """
    Build a mapping of company -> list of unique job titles seen at that company.
    Used to give Claude more context when classifying ambiguous company names.
    """
    result: dict[str, list[str]] = {}
    for _, row in df.iterrows():
        company = str(row["Company"]).strip()
        position = str(row.get("Position", "")).strip()
        if company and position and position != "nan":
            result.setdefault(company, [])
            if position not in result[company]:
                result[company].append(position)
    return result
