# linkedin-tree

Map your LinkedIn connections against an Ideal Customer Profile (ICP) and get a ranked CSV of leads to reach out to.

## Setup

### 1. Install dependencies

```bash
pip install -r requirements.txt
```

### 2. Set your Anthropic API key at .env file

ANTHROPIC_API_KEY="YOUR_ANTHROPIC_KEY"

### 3. Export your LinkedIn connections

1. Go to LinkedIn > **Me** > **Settings & Privacy**
2. Navigate to **Data Privacy** > **Get a copy of your data**
3. Select **Connections** and request the archive
4. LinkedIn will email you a download link (usually within 10 minutes)
5. Extract the ZIP and locate `Connections.csv`

## Usage

```bash
python3 main.py \
  --connections ./Connections.csv \
  --sector "e-commerce" \
  --model "B2B" \
  --size "10-200" \
  --output ./leads.csv
```

### Arguments

| Argument        | Required | Description                                      |
|-----------------|----------|--------------------------------------------------|
| `--connections` | Yes      | Path to LinkedIn `Connections.csv`               |
| `--sector`      | No       | Target sector, e.g. `"fintech"`, `"SaaS"`        |
| `--model`       | No       | Business model, e.g. `"B2B"`, `"marketplace"`    |
| `--size`        | No       | Employee range, e.g. `"10-200"`, `"50-500"`      |
| `--output`      | No       | Output CSV path (default: `./leads.csv`)         |
| `--threshold`   | No       | Minimum match score 0.0–1.0 (default: `0.6`)     |

## Output

The tool writes a CSV with these columns:

| Column               | Description                                      |
|----------------------|--------------------------------------------------|
| `name`               | Full name                                        |
| `company`            | Company name                                     |
| `position`           | Job title                                        |
| `email`              | Email address (if available in your connections) |
| `connected_on`       | Date you connected                               |
| `match_score`        | ICP match score (0.0 – 1.0)                     |
| `match_reason`       | One-line explanation from Claude                 |
| `linkedin_search_url`| Direct LinkedIn people search URL               |

Results are sorted by `match_score` descending. Only connections with a score ≥ `--threshold` are included.
