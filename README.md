# Zippto Night Owl: are late-night orders making or losing money?

**Answer:** losing. Night contribution margin was -Rs 21.52 per order (day +Rs 97.17) from 28 Sep to 22 Nov 2026. The free-delivery lift faded from 36.6% to about 0%.

## Run
```bash
pip install -r requirements.txt
streamlit run app.py          # uses the included cleaned data
```
To rebuild everything, copy the official dataset files into `data/raw/`, then:
```bash
python data_cleaning.py       # cleaned data, SQLite db, quality report
python analysis.py            # 12 SQL answers + pandas cross-check, unit economics
python experiment_analysis.py # A/B test, novelty, forecast, store economics
python generate_report.py     # PDF report and CFO memo
```

## Contents
`app.py` dashboard, `sql/` one query per question, `reports/` PDFs and result tables, `data/` cleaned data, `screenshots/`.

## Method notes
- Net revenue = 22% x (GMV - discount) + delivery fee (`cost_sheet.json`).
- Night = 00:00-04:00 IST. Night store cost Rs 2,300 per night-enabled store per night since launch, split over that night's orders.
- Refunds are deducted in net GMV and refund rate, not in the headline contribution margin (a sensitivity is reported).
- "Ask the Data" is a keyword lookup, not a language model.

## Deploy on Streamlit Community Cloud
Push this folder to a public GitHub repo, then on share.streamlit.io choose the repo and `app.py`.
Check the competition rules before publishing: `data/` holds row-level (pseudonymous) data derived from the official dataset. Raw files are git-ignored. No credentials are needed.
