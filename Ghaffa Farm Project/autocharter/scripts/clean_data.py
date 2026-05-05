"""
Clean CEIC xlsx exports for Ghaffar Farm Autocharter.

v3 — JpMorgan-presentable shapes:
  - one chart = one logical metric family with comparable scales
  - short series names; units in header parens
  - kg/week -> g/week so values are readable
  - province charts trimmed to top-5 by latest year
  - macro indicators split by scale-family
  - daily prices resampled to monthly mean (clean line chart, not blob)
  - ISO dates everywhere (so single-series time series is detected as a line,
    not a scatter)

Output -> autocharter/data/*.csv  with manifest.json
"""

from __future__ import annotations

import csv
import json
import re
from collections import defaultdict
from pathlib import Path
from datetime import datetime, date
from typing import List, Optional

import openpyxl

ROOT = Path(__file__).resolve().parents[2]
SRC_DIR = ROOT
OUT_DIR = ROOT / "autocharter" / "data"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def cell_str(v) -> str:
    if v is None:
        return ""
    if isinstance(v, (datetime, date)):
        return v.strftime("%Y-%m-%d")
    if isinstance(v, float) and v.is_integer():
        return str(int(v))
    return str(v).strip()


def parse_date(s: str) -> datetime:
    try:
        return datetime.strptime(s, "%Y-%m-%d")
    except Exception:
        return datetime.min


def parse_num(s: str) -> Optional[float]:
    s = (s or "").strip()
    if not s:
        return None
    try:
        return float(s)
    except Exception:
        return None


def read_sheet(path: Path):
    wb = openpyxl.load_workbook(path, data_only=True)
    ws = wb[wb.sheetnames[0]]
    titles, units, freqs = [], [], []
    for c in range(2, ws.max_column + 1):
        titles.append(cell_str(ws.cell(1, c).value))
        freqs.append(cell_str(ws.cell(3, c).value))
        units.append(cell_str(ws.cell(4, c).value))
    rows = []
    for r in range(8, ws.max_row + 1):
        date_val = ws.cell(r, 1).value
        if not date_val:
            continue
        vals = [cell_str(ws.cell(r, c).value) for c in range(2, ws.max_column + 1)]
        if all(v == "" for v in vals):
            continue
        rows.append([cell_str(date_val)] + vals)
    rows.sort(key=lambda r: parse_date(r[0]))
    return rows, titles, units, freqs


def write_csv(out_path: Path, header, rows):
    with out_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.writer(f)
        w.writerow(header)
        for r in rows:
            w.writerow(r)


def filter_rows_for_cols(rows, col_idxs):
    out = []
    for r in rows:
        sub = [r[i + 1] for i in col_idxs]
        if any(v != "" for v in sub):
            out.append([r[0]] + sub)
    return out


def resample_monthly_mean(rows: List[List[str]], n_value_cols: int) -> List[List[str]]:
    """Group rows by YYYY-MM and emit monthly mean per column. Date stamped to month-end."""
    buckets: dict = defaultdict(lambda: [(0.0, 0) for _ in range(n_value_cols)])
    for r in rows:
        d = parse_date(r[0])
        if d == datetime.min:
            continue
        key = d.strftime("%Y-%m")
        bucket = buckets[key]
        new_bucket = []
        for i in range(n_value_cols):
            n = parse_num(r[i + 1])
            tot, cnt = bucket[i]
            if n is not None:
                new_bucket.append((tot + n, cnt + 1))
            else:
                new_bucket.append((tot, cnt))
        buckets[key] = new_bucket
    out = []
    for key in sorted(buckets.keys()):
        bucket = buckets[key]
        # use first day of month as the timestamp (consistent with other monthly series)
        out_date = key + "-01"
        cells = []
        any_val = False
        for tot, cnt in bucket:
            if cnt == 0:
                cells.append("")
            else:
                cells.append(f"{tot/cnt:.0f}")
                any_val = True
        if any_val:
            out.append([out_date] + cells)
    return out


def short_province(s: str) -> str:
    s = re.sub(r"\s*\(.*?\)\s*$", "", s).strip()
    return s.split(":")[-1].strip()


def find_idx(titles, needle: str) -> Optional[int]:
    for i, t in enumerate(titles):
        if needle in t:
            return i
    return None


# ---------------------------------------------------------------------------
manifest = []


def emit(out_name, header, rows, chart_title, chart_kind="multiple-lines"):
    if not rows:
        print(f"  SKIP {out_name}: no data")
        return
    write_csv(OUT_DIR / out_name, header, rows)
    manifest.append({
        "file": out_name,
        "title": chart_title,
        "kind": chart_kind,
        "rows": len(rows),
        "value_cols": len(header) - 1,
    })
    print(f"  wrote {out_name}: {len(rows)} rows × {len(header)-1} series  [{chart_kind}]")


# ---------------------------------------------------------------------------
# 1. Daily traditional market prices -> resampled to MONTHLY MEAN
# ---------------------------------------------------------------------------
print("\n[1] beef_price_daily.csv  (resampled to monthly mean)")
rows, titles, units, freqs = read_sheet(SRC_DIR / "Beef Price.xlsx")
daily_idxs = [i for i, fq in enumerate(freqs) if "Daily" in fq]
def daily_label(t):
    m = re.search(r"Traditional Market:?\s*(.+)$", t)
    return (m.group(1).strip() if m else t).split(",")[0]
header = ["Date"] + [f"{daily_label(titles[i])} (IDR/kg)" for i in daily_idxs]
sub = filter_rows_for_cols(rows, daily_idxs)
sub_monthly = resample_monthly_mean(sub, len(daily_idxs))
emit("beef_price_daily.csv", header, sub_monthly,
     "Indonesia Beef: Traditional Market Price (IDR/kg, Monthly Mean)",
     chart_kind="multiple-lines")

# ---------------------------------------------------------------------------
# 2. Beef Monthly Retail (single, monthly)
# ---------------------------------------------------------------------------
print("\n[2] beef_price_monthly.csv")
rows, titles, units, freqs = read_sheet(SRC_DIR / "Indonesia Beef Price.xlsx")
header = ["Date", "Retail Price: Beef (IDR/kg)"]
sub = filter_rows_for_cols(rows, [0])
emit("beef_price_monthly.csv", header, sub,
     "Indonesia Beef: Monthly Retail Price (IDR/kg)",
     chart_kind="line")

# ---------------------------------------------------------------------------
# 3. Beef consumption: kg/week -> g/week, 3 series
# ---------------------------------------------------------------------------
print("\n[3] beef_consumption.csv")
rows, titles, units, freqs = read_sheet(SRC_DIR / "Indonesia beef consumption.xlsx")
def cons_label(t):
    if "Rural" in t: return "Rural"
    if "Urban" in t: return "Urban"
    return "Total"
header = ["Date"] + [f"{cons_label(t)} (g/week)" for t in titles]
sub = []
for r in rows:
    out = [r[0]]; has = False
    for v in r[1:]:
        n = parse_num(v)
        if n is None:
            out.append("")
        else:
            out.append(f"{n*1000:.0f}"); has = True
    if has:
        sub.append(out)
emit("beef_consumption.csv", header, sub,
     "Indonesia: Beef Weekly Per-Capita Consumption (g/week)",
     chart_kind="multiple-lines")

# ---------------------------------------------------------------------------
# 4. National livestock count (annual, million head)
# ---------------------------------------------------------------------------
print("\n[4] beef_livestock_national.csv")
rows, titles, units, freqs = read_sheet(SRC_DIR / "Indonesia Beef production.xlsx")
header = ["Date", "Beef Cattle Livestock (million head)"]
sub = []
for r in rows:
    n = parse_num(r[1])
    if n is not None:
        sub.append([r[0], f"{n/1_000_000:.2f}"])
emit("beef_livestock_national.csv", header, sub,
     "Indonesia: National Beef Cattle Livestock (Million Head)",
     chart_kind="line")

# ---------------------------------------------------------------------------
# 5. National meat production (annual, kt)
# ---------------------------------------------------------------------------
print("\n[5] beef_production_national.csv")
header = ["Date", "Beef Meat Production (kt)"]
sub = []
for r in rows:
    n = parse_num(r[2])
    if n is not None:
        sub.append([r[0], f"{n:.1f}"])
emit("beef_production_national.csv", header, sub,
     "Indonesia: National Beef Meat Production (kt)",
     chart_kind="line")

# ---------------------------------------------------------------------------
# 6. Top-5 provinces livestock (annual, head)
# ---------------------------------------------------------------------------
print("\n[6] beef_livestock_top_provinces.csv")
prov_idxs = [
    i for i, t in enumerate(titles)
    if t.startswith("Number of Livestock: Beef Cattle:") and ":" in t.split("Beef Cattle")[-1]
]
latest = {}
for r in reversed(rows):
    have = sum(1 for i in prov_idxs if r[i + 1] != "")
    if have >= len(prov_idxs) * 0.5:
        for i in prov_idxs:
            n = parse_num(r[i + 1])
            if n is not None:
                latest[i] = n
        break
top_idxs = sorted(latest.keys(), key=lambda i: -latest[i])[:5]
header = ["Date"] + [short_province(titles[i]) for i in top_idxs]
sub = []
for r in rows:
    out = [r[0]]; has = False
    for i in top_idxs:
        n = parse_num(r[i + 1])
        if n is None:
            out.append("")
        else:
            out.append(f"{n:.0f}"); has = True
    if has:
        sub.append(out)
emit("beef_livestock_top_provinces.csv", header, sub,
     "Indonesia: Beef Cattle Livestock — Top 5 Provinces (Head)",
     chart_kind="multiple-lines")

# ---------------------------------------------------------------------------
# 7. Beef import value (monthly, USD mn)
# ---------------------------------------------------------------------------
print("\n[7] beef_import_value.csv")
rows, titles, units, freqs = read_sheet(SRC_DIR / "Indonesia Bef Import.xlsx")
def imp_label(t):
    if "Edible Meat" in t: return "Meat & Edible Offal"
    if "Meat Preparations" in t: return "Meat & Meat Preparations"
    return t
header = ["Date"] + [f"{imp_label(t)} (USD mn)" for t in titles]
sub = filter_rows_for_cols(rows, list(range(len(titles))))
emit("beef_import_value.csv", header, sub,
     "Indonesia: Beef & Meat Import Value (USD mn, Monthly)",
     chart_kind="multiple-lines")

# ---------------------------------------------------------------------------
# 8. Cattle import — 3 key series
# ---------------------------------------------------------------------------
print("\n[8] cattle_import.csv")
rows, titles, units, freqs = read_sheet(SRC_DIR / "Indonesia Cattle Import.xlsx")
keep, names = [], []
i = find_idx(titles, "Cattle; Live, Pure-Bred Breeding Animals")
if i is not None: keep.append(i); names.append("Live Cattle: Pure-Bred (USD mn)")
i = find_idx(titles, "Cattle; Live, Other Than Pure-Bred Breeding Animals")
if i is not None and "Australia" not in titles[i]:
    keep.append(i); names.append("Live Cattle: Other (USD mn)")
i = find_idx(titles, "Australia: Cattle; Live, Other Than Pure-Bred")
if i is not None: keep.append(i); names.append("from Australia: Live Cattle Other (USD mn)")
header = ["Date"] + names
sub = filter_rows_for_cols(rows, keep)
emit("cattle_import.csv", header, sub,
     "Indonesia: Live Cattle Import Value by Type (USD mn, Monthly)",
     chart_kind="multiple-lines")

# ---------------------------------------------------------------------------
# 9. Macro: GDP growth (% series, annual Dec)
# ---------------------------------------------------------------------------
print("\n[9] macro_gdp_growth.csv")
rows, titles, units, freqs = read_sheet(SRC_DIR / "Indonesia Macro.xlsx")
def is_dec(d): return d.endswith("-12-01")
g_keep, g_names = [], []
i = find_idx(titles, "Real GDP: YoY: Annual: Indonesia")
if i is not None: g_keep.append(i); g_names.append("Real GDP YoY (%)")
i = find_idx(titles, "Real GDP: Annual Growth")
if i is not None: g_keep.append(i); g_names.append("Real GDP Annual Growth (%)")
i = find_idx(titles, "Real GDP per Person Employed")
if i is not None: g_keep.append(i); g_names.append("GDP / Person Employed (%)")
header = ["Date"] + g_names
sub = []
for r in rows:
    if not is_dec(r[0]):
        continue
    out = [r[0]]; has = False
    for i in g_keep:
        n = parse_num(r[i + 1])
        if n is None:
            out.append("")
        else:
            out.append(f"{n:.2f}"); has = True
    if has:
        sub.append(out)
emit("macro_gdp_growth.csv", header, sub,
     "Indonesia: GDP & Productivity Growth (%, Annual)",
     chart_kind="multiple-lines")

# ---------------------------------------------------------------------------
# 10. Macro: Population structure (% rural / urban / age 65+)
# ---------------------------------------------------------------------------
print("\n[10] macro_population_pct.csv")
p_keep, p_names = [], []
i = find_idx(titles, "Urban Population as % of Total")
if i is not None: p_keep.append(i); p_names.append("Urban (%)")
i = find_idx(titles, "Rural Population as % of Total")
if i is not None: p_keep.append(i); p_names.append("Rural (%)")
i = find_idx(titles, "Aged 65 and Above")
if i is not None: p_keep.append(i); p_names.append("Age 65+ (%)")
header = ["Date"] + p_names
sub = []
for r in rows:
    if not is_dec(r[0]):
        continue
    out = [r[0]]; has = False
    for i in p_keep:
        n = parse_num(r[i + 1])
        if n is None:
            out.append("")
        else:
            out.append(f"{n:.2f}"); has = True
    if has:
        sub.append(out)
emit("macro_population_pct.csv", header, sub,
     "Indonesia: Population Structure (% of Total, Annual)",
     chart_kind="multiple-lines")

# ---------------------------------------------------------------------------
# 11. Working population (annual Aug, millions) — ISO dates so it's parsed as line
# ---------------------------------------------------------------------------
print("\n[11] working_population.csv")
i = find_idx(titles, "Working Population")
header = ["Date", "Working Population (millions)"]
sub = []
if i is not None:
    for r in rows:
        if not r[0].endswith("-08-01"):
            continue
        n = parse_num(r[i + 1])
        if n is None:
            continue
        sub.append([r[0], f"{n/1000:.2f}"])
emit("working_population.csv", header, sub,
     "Indonesia: Working Population (Millions, Annual Aug)",
     chart_kind="line")

# ---------------------------------------------------------------------------
(OUT_DIR / "manifest.json").write_text(
    json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8"
)
print(f"\n  -> {len(manifest)} cleaned CSVs in {OUT_DIR}")
