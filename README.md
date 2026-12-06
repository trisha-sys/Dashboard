# Oizom Ops Dashboard (Streamlit)

Two dashboards built from the tracker workbook:

| Page | For | Built from |
|---|---|---|
| **Operations** | Ops / project team | `Projects 26-27` + `O&M 26-27`, linked to `Imported data of logistics` by Project ID / O&M KT ID |
| **Accounts · Purchase Orders** | Invoice / accounts team | `Imported data of purchase order` (cross-checked against the other sheets by PO number) |

Sheets are found by keyword (`project`, `o&m`, `logistic`, `purchase order`), so next year's tabs
(e.g. `Projects 27-28`) work without code changes.

## Run locally

```powershell
cd "$HOME\Desktop\ops-dashboard"
.\.venv\Scripts\streamlit run app.py
```

It opens at http://localhost:8501. Data comes from `data\Imported data.xlsx`. Replace that file,
or upload a newer workbook in the sidebar.

## Data clean-up done automatically

- Monthly header rows inside the PO sheet ("April 2026 PO's / COMPANY / …") are removed.
- Amounts like `€10.315,00`, `$ 520,00` and `₹18,96,516.00` are parsed and their currency is kept. Plain numbers are treated as USD.
- Payment entries `YES`, `Yes `, `Payment Recieved`, `50% Paid`, `UNPAID`, `Swift` and similar are grouped into Received / Partial / Unpaid / Swift sent / Not set.
- Logistics dates: Excel had flipped day and month on some `dd-mm-yyyy` entries. They are swapped back.
- IDs: `SE20260647KT` matches `SE20260647`, `DV2606003OM` matches `DV2606003_OM`, and a cell with two IDs links to both.

## Deploy (next step)

1. Push this folder to a **private** GitHub repo. `.gitignore` keeps `data/*.xlsx` and
   `secrets.toml` out of the repo.
2. On https://share.streamlit.io, choose **New app**, pick the repo, and set the main file to `app.py`.
3. In **App settings → Secrets**, paste the values from `.streamlit/secrets.toml.example`
   (`app_password`, and `data_url` once the Google Sheet link is ready).

## Live Google Sheet (step after that)

Set `data_url` to any link that returns the workbook as `.xlsx`, for example a Google Apps Script web
app that exports the sheet. The app re-fetches it every 5 minutes, and there's a **Refresh now** button.
