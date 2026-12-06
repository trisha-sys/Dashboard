"""Load and clean the 4 tracker sheets into tidy DataFrames.

Sheets are found by keyword (not exact name) so next FY's tabs such as
"Projects 27-28" keep working without code changes.

Linking rules
-------------
* Projects / O&M  <->  Logistics : by Project ID / O&M KT ID
  (Logistics column "Ready devices and KT ID"). IDs are normalised: upper-case,
  whitespace removed, a trailing "KT" dropped, and a cell holding several IDs
  ("FB20260603 ( FB2606003_OM )") links to each of them.
* Purchase orders  <->  Projects / O&M / Logistics : by PO number
  (upper-case, whitespace removed).
"""
from __future__ import annotations

import datetime as dt
import io
import re

import numpy as np
import pandas as pd

STAGES = ["Initiated", "Kick-off", "Production", "Packed", "Dispatched", "Delivered"]
STATUS_ORDER = STAGES + ["Hold", "Cancel", "Not set"]
PRE_DISPATCH = {"Initiated", "Kick-off", "Production", "Packed"}

ID_RE = re.compile(r"[A-Z]{2}\d{6,8}(?:KT)?(?:_?OM|_ADDON)?")

SHEET_KEYWORDS = {
    "po": ["purchase order"],
    "logistics": ["logistic"],
    "projects": ["project"],
    "om": ["o&m", "o & m"],
}


# --------------------------------------------------------------------------- helpers
def _clean_cols(df: pd.DataFrame) -> pd.DataFrame:
    df.columns = [" ".join(str(c).split()) for c in df.columns]
    return df


def _text(s: pd.Series) -> pd.Series:
    """Strip/collapse whitespace; empty -> NaN."""
    out = s.astype("string").str.replace(r"\s+", " ", regex=True).str.strip()
    return out.mask(out.isin(["", "-", "nan", "NaN", "None"]))


def _id_tokens(value) -> list[str]:
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return []
    raw = re.sub(r"\s+", "", str(value).upper())
    toks = ID_RE.findall(raw)
    if not toks and raw:
        toks = [raw]
    return [id_key(t) for t in toks]


def id_key(value) -> str:
    s = re.sub(r"\s+", "", str(value).upper())
    s = re.sub(r"(\d{7})OM$", r"\1_OM", s)  # "DV2606003OM" -> "DV2606003_OM"
    if s.endswith("KT") and "_" not in s:
        s = s[:-2]
    return s


def po_key(value):
    if value is None or pd.isna(value):
        return pd.NA
    s = re.sub(r"\s+", "", str(value).upper())
    return s or pd.NA


def _excel_serial(n: float) -> pd.Timestamp:
    return pd.Timestamp("1899-12-30") + pd.Timedelta(days=float(n))


def parse_date(value, swap_datetimes: bool = False):
    """Parse the mixed date cells found in the sheets.

    swap_datetimes: the logistics sheet stores dd-mm-yyyy text, and Excel turned
    some of it into real dates with day and month swapped (every such cell has
    day <= 12), so those are swapped back.
    """
    if value is None or (isinstance(value, float) and np.isnan(value)) or value is pd.NaT:
        return pd.NaT
    if isinstance(value, (dt.datetime, dt.date, pd.Timestamp)):
        ts = pd.Timestamp(value)
        if swap_datetimes and ts.day <= 12:
            try:
                ts = ts.replace(month=ts.day, day=ts.month)
            except ValueError:
                pass
        return ts.normalize()
    if isinstance(value, (int, float)):
        return _excel_serial(value) if 20000 < value < 80000 else pd.NaT
    s = str(value).strip().replace("Sept", "Sep")
    if not s:
        return pd.NaT
    m = re.fullmatch(r"(\d{1,2})[/\-.](\d{1,2})[/\-.](\d{2}|\d{4})", s)
    if m:  # 30/05/2026, 8/14/2026, 14-04-2026, 10/25/26 -> whichever part can't be a month is the day
        a, b, y = int(m.group(1)), int(m.group(2)), int(m.group(3))
        y = y + 2000 if y < 100 else y
        day, month = (b, a) if (b > 12 and a <= 12) else (a, b)
        try:
            return pd.Timestamp(year=y, month=month, day=day)
        except ValueError:
            return pd.NaT
    return pd.to_datetime(s, errors="coerce")


def _dates(s: pd.Series, swap=False) -> pd.Series:
    return pd.to_datetime(s.map(lambda v: parse_date(v, swap)), errors="coerce")


def _find_sheet(names: list[str], key: str) -> str | None:
    for n in names:
        low = n.lower()
        if any(kw in low for kw in SHEET_KEYWORDS[key]):
            return n
    return None


# --------------------------------------------------------------------------- normalisers
def norm_status(s: pd.Series) -> pd.Series:
    t = _text(s).str.lower()
    mapping = {
        "initiated": "Initiated", "kick-off": "Kick-off", "kickoff": "Kick-off", "kick off": "Kick-off",
        "production": "Production", "packed": "Packed", "dispatched": "Dispatched",
        "delivered": "Delivered", "hold": "Hold", "on hold": "Hold",
        "cancel": "Cancel", "cancelled": "Cancel", "canceled": "Cancel",
    }
    return t.map(mapping).fillna(t.str.title()).fillna("Not set")


def norm_payment(s: pd.Series) -> pd.Series:
    """Logistics / PO payment column -> Received | Partial | Unpaid | Swift sent | Not set."""
    def f(v):
        if v is None or pd.isna(v):
            return "Not set"
        t = str(v).strip().lower()
        if not t or t == "-":
            return "Not set"
        if "%" in t or "/" in t and any(ch.isdigit() for ch in t):
            return "Partial"
        if t.startswith("yes") or "received" in t or "recieved" in t:
            return "Received"
        if "unpaid" in t or "unapid" in t:
            return "Unpaid"
        if "swift" in t:
            return "Swift sent"
        return str(v).strip().title()
    return s.map(f)


def norm_paid_unpaid(s: pd.Series) -> pd.Series:
    def f(v):
        if v is None or pd.isna(v):
            return "Not set"
        t = str(v).strip().lower()
        if t.startswith("paid/"):
            return "Not set"
        if t in ("paid",):
            return "Paid"
        if t in ("unpaid", "unapid"):
            return "Unpaid"
        return t.title()
    return s.map(f)


def norm_om_type(s: pd.Series) -> pd.Series:
    def f(v):
        if v is None or pd.isna(v):
            return "Not set"
        t = re.sub(r"[\s\-]", "", str(v).lower())
        if t in ("o&m", "o$m"):
            return "O&M"
        if "warranty" in t:
            return "Under Warranty"
        if t.startswith("spare"):
            return "Spare"
        if t.startswith("addon"):
            return "Add-on"
        if t.startswith("replacement"):
            return "Replacement"
        return "Other"
    return s.map(f)


COUNTRY_FIX = {
    "Usa": "USA", "Uae": "UAE", "United Arab Emirates": "UAE", "Uk": "UK", "Uk, London": "UK",
    "Uk , London": "UK", "London": "UK", "Uk,London": "UK",
}


def norm_country(s: pd.Series) -> pd.Series:
    t = _text(s).str.title()
    return t.map(lambda v: COUNTRY_FIX.get(v, v) if pd.notna(v) else v)


def norm_poc(s: pd.Series) -> pd.Series:
    return _text(s).str.replace(r"\s*/\s*", ", ", regex=True).str.title()


def parse_amount(value):
    """-> (amount: float, currency: str). Plain numbers are assumed USD."""
    if value is None or (isinstance(value, float) and np.isnan(value)):
        return np.nan, "USD"
    if isinstance(value, (int, float)):
        return float(value), "USD"
    s = str(value).strip()
    cur = "EUR" if "€" in s else "INR" if "₹" in s else "USD"
    num = re.sub(r"[^\d.,]", "", s)
    if not num:
        return np.nan, cur
    if re.search(r",\d{1,2}$", num):          # European: 10.315,00
        num = num.replace(".", "").replace(",", ".")
    else:                                     # 1,234.50 / 18,96,516.00
        num = num.replace(",", "")
    try:
        return float(num), cur
    except ValueError:
        return np.nan, cur


# --------------------------------------------------------------------------- sheet loaders
def load_po(xl: pd.ExcelFile, sheet: str) -> pd.DataFrame:
    raw = pd.read_excel(xl, sheet_name=sheet, header=None)
    raw = raw.iloc[:, :8]
    raw.columns = ["PO Number", "Company", "Country", "Date", "Amount", "PI", "Payment Terms", "Payment Received"]
    # Rows whose "Company" cell says COMPANY are the monthly section headers.
    is_header = _text(raw["Company"]).str.upper().eq("COMPANY").fillna(False)
    section = raw["PO Number"].where(is_header).ffill()
    df = raw[~is_header].copy()
    df["Section"] = _text(section[~is_header])
    df = df[df[["PO Number", "Company", "Amount", "PI"]].notna().any(axis=1)]

    df["PO Number"] = _text(df["PO Number"])
    df["Company"] = _text(df["Company"])
    df["Country"] = norm_country(df["Country"])
    df["Date"] = _dates(df["Date"])
    # Fall back to the month in the section header ("April 2026 PO's") when Date is blank.
    sec_month = pd.to_datetime(df["Section"].str.extract(r"([A-Za-z]+\s+\d{4})")[0]
                               .str.replace(r"\s+", " ", regex=True), format="%B %Y", errors="coerce")
    df["Month"] = df["Date"].dt.to_period("M").dt.to_timestamp().fillna(sec_month)
    amt = df["Amount"].map(parse_amount)
    df["Amount"] = amt.map(lambda t: t[0]).astype(float)
    df["Currency"] = amt.map(lambda t: t[1])
    df["PI"] = _text(df["PI"])
    df["Payment Terms"] = _text(df["Payment Terms"]).str.replace(r"\s+", " ", regex=True)
    df["Payment Raw"] = _text(df["Payment Received"])
    df["Payment"] = norm_payment(df["Payment Received"]).replace({"Not set": "Pending"})
    df["po_key"] = df["PO Number"].map(po_key)
    df = df.drop(columns=["Payment Received", "Section"]).reset_index(drop=True)
    return df


def load_logistics(xl: pd.ExcelFile, sheet: str) -> pd.DataFrame:
    df = _clean_cols(pd.read_excel(xl, sheet_name=sheet))
    cols = list(df.columns)
    rename = {}
    for c in cols:
        low = c.lower()
        if low == "date":
            rename[c] = "Ship Date"
        elif "deadline" in low:
            rename[c] = "Deadline"
        elif "kt id" in low or "ready devices" in low:
            rename[c] = "Ref ID"
        elif "organization" in low:
            rename[c] = "Organization"
        elif "payment received" in low:
            rename[c] = "Payment Raw"
        elif low == "po":
            rename[c] = "PO Number"
        elif low == "awb":
            rename[c] = "AWB"
        elif low == "remark":
            rename[c] = "Remark"
        elif "invoice" in low:
            rename[c] = "Invoice No"
        elif "payment %" in low:
            rename[c] = "Payment %"
        elif low.startswith("unnamed"):
            rename[c] = "Items"
    df = df.rename(columns=rename)
    for c in ["Ship Date", "Deadline", "Ref ID", "Organization", "Payment Raw", "PO Number", "Items", "AWB",
              "Remark", "Invoice No"]:
        if c not in df:
            df[c] = pd.NA
    df = df[df[["Ref ID", "Organization", "AWB", "PO Number"]].notna().any(axis=1)].copy()
    df = df[~_text(df["Ref ID"]).str.lower().eq("ready devices and kt id").fillna(False)]

    df["Ship Date"] = _dates(df["Ship Date"], swap=True)
    df["Deadline"] = _dates(df["Deadline"], swap=True)
    df["Ref ID"] = _text(df["Ref ID"])
    df["Organization"] = _text(df["Organization"])
    df["Payment"] = norm_payment(df["Payment Raw"])
    df["PO Number"] = _text(df["PO Number"])
    df["Items"] = _text(df["Items"])
    df["AWB"] = df["AWB"].map(lambda v: str(int(v)) if isinstance(v, float) and not np.isnan(v) else v)
    df["AWB"] = _text(df["AWB"])
    df["Remark"] = _text(df["Remark"])
    df["Invoice No"] = _text(df["Invoice No"])
    df["keys"] = df["Ref ID"].map(_id_tokens)
    df["Kind"] = df["Ref ID"].fillna("").str.upper().map(
        lambda s: "O&M" if re.search(r"_?OM\b", s.strip()) else "Add-on" if "ADDON" in s
        else "Project" if s else "Not set")
    df["po_key"] = df["PO Number"].map(po_key)
    keep = ["Ship Date", "Deadline", "Ref ID", "Kind", "Organization", "Items", "PO Number", "AWB",
            "Payment", "Payment Raw", "Invoice No", "Remark", "keys", "po_key"]
    return df[keep].reset_index(drop=True)


def load_projects(xl: pd.ExcelFile, sheet: str) -> pd.DataFrame:
    df = _clean_cols(pd.read_excel(xl, sheet_name=sheet))
    df = df.rename(columns={"Org Name": "Organization", "Ver.": "Version",
                            "Expected Packaging date": "Expected Packing"})
    df = df.loc[:, ~df.columns.str.startswith("Unnamed")]
    df = df[df["Project ID"].notna() | df["Organization"].notna()].copy()
    for c in ["Initiation Date", "Packaging Date", "Expected Packing", "Dispatch Date", "Expected Calibration Date"]:
        if c in df:
            df[c] = _dates(df[c])
    for c in ["Project ID", "Organization", "Device ID", "Product", "Product Type", "Comments", "Location",
              "Application", "PO Number", "Version"]:
        if c in df:
            df[c] = _text(df[c])
    df["Product Type"] = df["Product Type"].str.title()
    df["Status"] = norm_status(df["Status"])
    df["POC"] = norm_poc(df["POC"])
    df["Qty"] = pd.to_numeric(df["Qty"], errors="coerce")
    df["key"] = df["Project ID"].map(lambda v: id_key(v) if pd.notna(v) else pd.NA)
    df["po_key"] = df["PO Number"].map(po_key)
    return df.reset_index(drop=True)


def load_om(xl: pd.ExcelFile, sheet: str) -> pd.DataFrame:
    df = _clean_cols(pd.read_excel(xl, sheet_name=sheet))
    df = df.rename(columns={"Organization Name": "Organization", "Ver": "Version",
                            "Sensor / Components": "Components", "O&M / Spare / Add-on": "Type Raw",
                            "Expected Packaging date": "Expected Packing", "Paid / Unpaid": "Paid Raw"})
    df = df.loc[:, ~df.columns.str.startswith("Unnamed")]
    df = df[df["O&M KT ID"].notna() | df["Organization"].notna()].copy()
    for c in ["Initiation Date", "Packaging Date", "Expected Packing", "Dispatch Date", "Expected Calibration Date"]:
        if c in df:
            df[c] = _dates(df[c])
    for c in ["O&M KT ID", "Organization", "Device ID", "Components", "Location", "Comments", "PO Number", "Version"]:
        if c in df:
            df[c] = _text(df[c])
    df["Type"] = norm_om_type(df["Type Raw"])
    df["Paid"] = norm_paid_unpaid(df["Paid Raw"])
    df["Status"] = norm_status(df["Status"])
    df["POC"] = norm_poc(df["POC"])
    df["Qty"] = pd.to_numeric(df["Qty"], errors="coerce")
    df["key"] = df["O&M KT ID"].map(lambda v: id_key(v) if pd.notna(v) else pd.NA)
    df["po_key"] = df["PO Number"].map(po_key)
    return df.reset_index(drop=True)


# --------------------------------------------------------------------------- combined views
def _rollup_status(statuses: pd.Series) -> str:
    vals = [s for s in statuses.dropna() if s != "Not set"]
    if not vals:
        return "Not set"
    live = [s for s in vals if s != "Cancel"]
    if not live:
        return "Cancel"
    if "Hold" in live:
        return "Hold"
    staged = [s for s in live if s in STAGES]
    return min(staged, key=STAGES.index) if staged else live[0]


def _join(vals) -> str | None:
    seen = []
    for v in vals:
        if pd.notna(v) and str(v) not in seen:
            seen.append(str(v))
    return ", ".join(seen) if seen else None


def build_orders(projects: pd.DataFrame, om: pd.DataFrame, logistics: pd.DataFrame,
                 today: pd.Timestamp | None = None) -> pd.DataFrame:
    """One row per Project ID / O&M KT ID, with its logistics joined on."""
    today = today or pd.Timestamp.today().normalize()

    p = projects.dropna(subset=["key"]).groupby("key", sort=False).agg(
        ID=("Project ID", "first"), Organization=("Organization", "first"),
        Items=("Product", _join), Qty=("Qty", "sum"), Status=("Status", _rollup_status),
        Initiated=("Initiation Date", "min"), **{"Expected Packing": ("Expected Packing", "max")},
        Dispatched=("Dispatch Date", "max"), POC=("POC", "first"), Location=("Location", "first"),
        **{"PO Number": ("PO Number", _join)}, Application=("Application", "first"),
        Lines=("Project ID", "size"),
    ).reset_index()
    p.insert(0, "Type", "Project")
    p["Category"] = "Project"
    p["Paid (O&M)"] = pd.NA

    o = om.dropna(subset=["key"]).groupby("key", sort=False).agg(
        ID=("O&M KT ID", "first"), Organization=("Organization", "first"),
        Items=("Components", _join), Qty=("Qty", "sum"), Status=("Status", _rollup_status),
        Initiated=("Initiation Date", "min"), **{"Expected Packing": ("Expected Packing", "max")},
        Dispatched=("Dispatch Date", "max"), POC=("POC", "first"), Location=("Location", "first"),
        **{"PO Number": ("PO Number", _join)}, Category=("Type", "first"),
        **{"Paid (O&M)": ("Paid", "first")}, Lines=("O&M KT ID", "size"),
    ).reset_index()
    o.insert(0, "Type", "O&M")
    o["Application"] = pd.NA

    orders = pd.concat([p, o], ignore_index=True)

    lg = logistics.explode("keys").dropna(subset=["keys"])
    lg_agg = lg.groupby("keys").agg(
        **{"Ship Date": ("Ship Date", "max"), "AWB": ("AWB", _join),
           "Logistics Payment": ("Payment", "last"), "Shipments": ("Ref ID", "size")}
    )
    orders = orders.merge(lg_agg, left_on="key", right_index=True, how="left")
    orders["Shipments"] = orders["Shipments"].fillna(0).astype(int)
    orders["In Logistics"] = orders["Shipments"] > 0
    orders["Overdue"] = orders["Status"].isin(PRE_DISPATCH) & (orders["Expected Packing"] < today)
    end = orders["Dispatched"].where(orders["Status"].isin(["Dispatched", "Delivered"]), today)
    orders["Days Open"] = (end - orders["Initiated"]).dt.days
    orders["Status"] = pd.Categorical(orders["Status"], categories=STATUS_ORDER, ordered=True)
    return orders


def link_po(po: pd.DataFrame, orders: pd.DataFrame, projects: pd.DataFrame, om: pd.DataFrame,
            logistics: pd.DataFrame) -> pd.DataFrame:
    """Add order / shipping status to each PO row for the accounts team."""
    links = pd.concat([
        projects[["po_key", "key", "Project ID"]].rename(columns={"Project ID": "ID"}),
        om[["po_key", "key", "O&M KT ID"]].rename(columns={"O&M KT ID": "ID"}),
    ]).dropna(subset=["po_key", "key"])
    st = orders.set_index("key")["Status"].astype(str)
    links["Status"] = links["key"].map(st)
    agg = links.groupby("po_key").agg(
        **{"Linked IDs": ("ID", _join), "Order Status": ("Status", _rollup_status)})
    ship = logistics.dropna(subset=["po_key"]).groupby("po_key").agg(
        **{"Shipped On": ("Ship Date", "max"), "AWB": ("AWB", _join)})
    out = po.merge(agg, left_on="po_key", right_index=True, how="left")
    out = out.merge(ship, left_on="po_key", right_index=True, how="left")
    out["Order Status"] = out["Order Status"].fillna("Not linked")
    out["Shipped"] = out["AWB"].notna() | out["Order Status"].isin(["Dispatched", "Delivered"])
    return out


# --------------------------------------------------------------------------- entry point
def fetch_workbook(url: str, timeout: int = 90) -> bytes:
    """Download the workbook from data_url. Accepts raw .xlsx bytes or the base64 text that
    apps_script/Code.gs returns; raises RuntimeError with a plain-English reason otherwise."""
    import base64
    import urllib.request

    req = urllib.request.Request(url, headers={"User-Agent": "ops-dashboard"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        body = r.read()
    if body[:2] == b"PK":  # already an .xlsx (zip)
        return body
    text = body.strip()
    if text.lower().startswith(b"unauthorized"):
        raise RuntimeError("the Apps Script rejected the key - data_url must end with ?key= and the same "
                           "value as TOKEN in the script")
    if text.startswith(b"<"):
        raise RuntimeError("got a web page instead of data - deploy the Apps Script with "
                           "'Who has access: Anyone'")
    if text.lower().startswith(b"error"):
        raise RuntimeError(f"the Apps Script couldn't export the sheet ({text[:40].decode(errors='ignore')})")
    try:
        data = base64.b64decode(text)
    except Exception as e:
        raise RuntimeError(f"unexpected response from the Apps Script ({e})") from e
    if data[:2] != b"PK":
        raise RuntimeError("the Apps Script response isn't an Excel workbook")
    return data


def load_all(xlsx_bytes: bytes) -> dict:
    xl = pd.ExcelFile(io.BytesIO(xlsx_bytes))
    names = xl.sheet_names
    found = {k: _find_sheet(names, k) for k in SHEET_KEYWORDS}
    missing = [k for k, v in found.items() if v is None]
    if missing:
        raise ValueError(f"Could not find sheet(s) for {missing}. Sheets in file: {names}")

    po = load_po(xl, found["po"])
    logistics = load_logistics(xl, found["logistics"])
    projects = load_projects(xl, found["projects"])
    om = load_om(xl, found["om"])
    orders = build_orders(projects, om, logistics)
    po_linked = link_po(po, orders, projects, om, logistics)

    known = set(orders["key"])
    logistics["Linked"] = logistics["keys"].map(lambda ks: any(k in known for k in ks))
    return {
        "sheets": found, "po": po_linked, "logistics": logistics,
        "projects": projects, "om": om, "orders": orders,
    }
