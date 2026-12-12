#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
result-nu.site collage-portal queue stats
- Fetches every page of https://result-nu.site/collage-portal/queue.php
- Shows: total requests, done (তৈরি) vs pending (অপেক্ষায়),
  total students extracted, per-college / per-exam / per-department counts
- Saves queue-data.csv and queue-stats.json next to this script

Run:  python3 result_nu_queue_stats.py
Needs: requests  (pip install requests)
"""
import csv
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

import requests

BASE = "https://result-nu.site/collage-portal/queue.php"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; queue-stats/1.0)"}
BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")


def fetch_page(session, page):
    url = BASE if page == 1 else f"{BASE}?page={page}"
    r = session.get(url, headers=HEADERS, timeout=30)
    r.raise_for_status()
    return r.text


def parse_rows(html):
    rows = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.S):
        cells = [re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", c)).strip()
                 for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if len(cells) >= 5 and cells[0]:
            rows.append({
                "college": cells[0],
                "department": cells[1],
                "exam": cells[2],
                "status": cells[3],
                "time": cells[4],
            })
    return rows


def main():
    session = requests.Session()
    first = fetch_page(session, 1)
    pages = sorted({int(p) for p in re.findall(r"page=(\d+)", first)})
    last_page = max(pages) if pages else 1
    m = re.search(r"মোট\s*([০-৯0-9]+)টি\s*অনুরোধ", first)
    site_total = int(m.group(1).translate(BN_DIGITS)) if m else None

    all_rows = parse_rows(first)
    print(f"Page 1/{last_page}: {len(all_rows)} rows")
    for page in range(2, last_page + 1):
        time.sleep(0.5)  # be polite
        try:
            rows = parse_rows(fetch_page(session, page))
        except Exception as e:
            print(f"Page {page} failed: {e}", file=sys.stderr)
            continue
        print(f"Page {page}/{last_page}: {len(rows)} rows")
        all_rows.extend(rows)

    done = [r for r in all_rows if "তৈরি" in r["status"]]
    pending = [r for r in all_rows if "অপেক্ষায়" in r["status"]]
    other = [r for r in all_rows if r not in done and r not in pending]
    students = 0
    for r in done:
        n = re.search(r"([০-৯0-9]+)\s*জন", r["status"])
        if n:
            students += int(n.group(1).translate(BN_DIGITS))

    by_college = Counter(r["college"] for r in all_rows)
    by_exam = Counter(r["exam"] for r in all_rows)
    by_dept = Counter(r["department"] for r in all_rows)
    done_by_college = Counter(r["college"] for r in done)

    print("\n========== TOTAL ==========")
    print(f"Site header total requests : {site_total}")
    print(f"Rows collected             : {len(all_rows)}")
    print(f"Done (তৈরি)               : {len(done)}")
    print(f"Pending (অপেক্ষায়)         : {len(pending)}")
    if other:
        print(f"Other status               : {len(other)}")
    print(f"Students extracted (done)  : {students}")
    print(f"Distinct colleges          : {len(by_college)}")

    print("\n===== TOP COLLEGES (requests) =====")
    for college, n in by_college.most_common(20):
        print(f"{n:4d}  {college}  (done: {done_by_college.get(college, 0)})")

    print("\n===== BY EXAM =====")
    for exam, n in by_exam.most_common():
        print(f"{n:4d}  {exam}")

    print("\n===== TOP DEPARTMENTS =====")
    for dept, n in by_dept.most_common(15):
        print(f"{n:4d}  {dept}")

    here = Path(__file__).resolve().parent
    with open(here / "queue-data.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["college", "department", "exam", "status", "time"])
        w.writeheader()
        w.writerows(all_rows)
    stats = {
        "site_total": site_total,
        "rows_collected": len(all_rows),
        "done": len(done),
        "pending": len(pending),
        "students_extracted": students,
        "distinct_colleges": len(by_college),
        "by_college": dict(by_college.most_common()),
        "done_by_college": dict(done_by_college.most_common()),
        "by_exam": dict(by_exam.most_common()),
        "by_department": dict(by_dept.most_common()),
    }
    with open(here / "queue-stats.json", "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)
    print(f"\nSaved: {here / 'queue-data.csv'}")
    print(f"Saved: {here / 'queue-stats.json'}")


if __name__ == "__main__":
    main()
