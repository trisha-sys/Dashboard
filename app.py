"""Oizom Ops dashboard - entry point.

Run locally:   streamlit run app.py

Data source (first one found wins):
  1. A file uploaded in the sidebar (this session only)
  2. secrets  data_url  - a link that returns the workbook as .xlsx
     (e.g. a Google Sheet export link / Apps Script web app - see README)
  3. data/Imported data.xlsx  (or any .xlsx in data/)
"""
from __future__ import annotations

import hmac
import urllib.request
from pathlib import Path

import pandas as pd
import streamlit as st

import data as dm

st.set_page_config(page_title="Oizom Ops Dashboard", page_icon=":material/monitoring:", layout="wide")

import theme  # noqa: E402

theme.inject()

DATA_DIR = Path(__file__).parent / "data"


def secret(name: str, default=None):
    try:
        return st.secrets.get(name, default)
    except Exception:  # no secrets.toml at all
        return default


# --------------------------------------------------------------------------- password gate
def check_password() -> bool:
    expected = secret("app_password")
    if not expected:
        return True
    if st.session_state.get("authed"):
        return True
    st.title("Oizom Ops Dashboard")
    pw = st.text_input("Password", type="password")
    if pw:
        if hmac.compare_digest(pw, str(expected)):
            st.session_state["authed"] = True
            st.rerun()
        st.error("Wrong password")
    return False


if not check_password():
    st.stop()


# --------------------------------------------------------------------------- data
@st.cache_data(ttl=300, show_spinner="Fetching latest sheet…")
def fetch_url(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "ops-dashboard"})
    with urllib.request.urlopen(req, timeout=60) as r:
        return r.read()


@st.cache_data(show_spinner="Crunching the sheets…")
def parse(xlsx: bytes) -> dict:
    return dm.load_all(xlsx)


def local_file() -> Path | None:
    preferred = DATA_DIR / "Imported data.xlsx"
    if preferred.exists():
        return preferred
    files = sorted(DATA_DIR.glob("*.xlsx"), key=lambda p: p.stat().st_mtime, reverse=True)
    return files[0] if files else None


with st.sidebar:
    src_box = st.expander("Data source", icon=":material/database:")
    with src_box:
        upload = st.file_uploader("Upload a newer workbook (.xlsx)", type=["xlsx"],
                                  help="Overrides the saved data for this browser session only.")

source_label, xlsx = None, None
if upload is not None:
    xlsx, source_label = upload.getvalue(), f"Uploaded: {upload.name}"
elif secret("data_url"):
    try:
        xlsx, source_label = fetch_url(secret("data_url")), "Live Google Sheet"
    except Exception as e:  # fall back to local copy
        st.sidebar.warning(f"Couldn't reach the live sheet ({e}). Using the local copy.")
if xlsx is None and (lf := local_file()):
    xlsx, source_label = lf.read_bytes(), f"File: {lf.name}"

if xlsx is None:
    st.title("Oizom Ops Dashboard")
    st.info("No data yet. Upload the tracker workbook (.xlsx) in the sidebar to get started.")
    st.stop()

try:
    st.session_state["data"] = parse(xlsx)
except Exception as e:
    st.error(f"Couldn't read the workbook: {e}")
    st.stop()

with src_box:
    st.caption(f"Source: {source_label}")
    if secret("data_url") and upload is None:
        if st.button("Refresh now", icon=":material/refresh:"):
            fetch_url.clear()
            st.rerun()
        st.caption("Auto-refreshes every 5 minutes.")

pg = st.navigation(
    {
        "Dashboards": [
            st.Page("views/operations.py", title="Operations", icon=":material/precision_manufacturing:",
                    default=True),
            st.Page("views/insights.py", title="Insights", icon=":material/insights:"),
            st.Page("views/accounts.py", title="Accounts · Purchase Orders", icon=":material/receipt_long:"),
        ]
    }
)
pg.run()
