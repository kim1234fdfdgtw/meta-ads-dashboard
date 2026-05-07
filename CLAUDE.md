# Meta Ads 베스트 소재 대시보드

Streamlit-based dashboard for querying Meta (Facebook) Ads performance data, displaying creative thumbnails, and exporting Excel reports.

## Project Structure

```
meta-ads-dashboard/
├── app.py              # Single-file Streamlit application
├── requirements.txt    # Python dependencies
├── secrets.toml.example
└── .streamlit/
    └── secrets.toml    # Local secrets (gitignored)
```

## Setup

```bash
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

For Meta API credentials, copy `secrets.toml.example` to `.streamlit/secrets.toml` and fill in:
- `META_ACCESS_TOKEN` — Meta Graph API access token (requires `ads_read` permission)
- `META_AD_ACCOUNT_ID` — Ad account ID in `act_XXXXXXXXXX` format

## Running

```bash
streamlit run app.py
```

App runs at `http://localhost:8501`.

## Key Constants (app.py)

- `META_GRAPH` / `META_VERSION` — API base URL and version (currently `v21.0`)
- `CONVERSION_ACTIONS` — list of action types counted as conversions

## Core Functions

- `meta_get(url, params_tuple)` — cached Meta Graph API GET with retry logic
- `fetch_ad_insights(token, account_id, since, until, status_filter)` — paginated ad fetch
- `parse_ad_data(ads, sort_by, ascending)` — converts raw API response to DataFrame with computed CTR/CPC/CVR/CPM
- `get_thumbnail(creative_id, token)` — cached thumbnail URL lookup
- `create_excel_download(df, token, since, until)` — generates openpyxl workbook with embedded images

## Dependencies

See `requirements.txt`. Key packages: `streamlit`, `pandas`, `requests`, `openpyxl`, `Pillow`.
