import argparse
import os
import sys

from dotenv import load_dotenv

load_dotenv()

from classifier import classify_companies, select_best_contacts
from exporter import build_output, write_csv
from parser import build_company_titles, load_connections


def main():
    parser = argparse.ArgumentParser(
        description="Map LinkedIn connections against an ICP and output a ranked CSV of leads."
    )
    parser.add_argument(
        "--connections",
        required=True,
        metavar="PATH",
        help="Path to LinkedIn Connections.csv export",
    )
    parser.add_argument(
        "--sector",
        default="",
        metavar="SECTOR",
        help='Target sector, e.g. "fintech", "e-commerce", "SaaS"',
    )
    parser.add_argument(
        "--model",
        default="",
        metavar="MODEL",
        help='Business model, e.g. "B2B", "marketplace"',
    )
    parser.add_argument(
        "--size",
        default="",
        metavar="RANGE",
        help='Employee count range, e.g. "10-200"',
    )
    parser.add_argument(
        "--output",
        default="./leads.csv",
        metavar="PATH",
        help="Output CSV path (default: ./leads.csv)",
    )
    parser.add_argument(
        "--threshold",
        type=float,
        default=0.6,
        metavar="FLOAT",
        help="Minimum match score to include (default: 0.6)",
    )

    args = parser.parse_args()

    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("Error: ANTHROPIC_API_KEY environment variable is not set.", file=sys.stderr)
        sys.exit(1)

    if not os.path.isfile(args.connections):
        print(f"Error: Connections file not found: {args.connections}", file=sys.stderr)
        sys.exit(1)

    print(f"Loading connections from {args.connections}...")
    df = load_connections(args.connections)
    print(f"Loaded {len(df)} connections.")

    company_titles = build_company_titles(df)
    companies = list(company_titles.keys())
    print(f"Found {len(companies)} unique companies.")

    icp = {"sector": args.sector, "model": args.model, "size": args.size}

    scores = classify_companies(
        companies=companies,
        company_titles=company_titles,
        sector=args.sector,
        model=args.model,
        size=args.size,
    )

    # Build the people list only for companies that passed the threshold
    matched_company_people: dict[str, list[dict]] = {}
    for company, group in df.groupby("Company"):
        entry = scores.get(company)
        if entry and entry["score"] >= args.threshold:
            people = []
            for _, row in group.iterrows():
                name = (
                    str(row["First Name"]).strip() + " " + str(row["Last Name"]).strip()
                ).strip()
                position = str(row.get("Position", "")).strip()
                if position == "nan":
                    position = ""
                people.append({"name": name, "position": position})
            matched_company_people[company] = people

    contact_picks = select_best_contacts(matched_company_people, icp)

    output_df = build_output(df, scores, contact_picks, threshold=args.threshold)
    write_csv(output_df, args.output)


if __name__ == "__main__":
    main()
