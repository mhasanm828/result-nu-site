#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
result-nu.site collage-portal queue stats
- Fetches every page of https://result-nu.site/collage-portal/queue.php
- Shows: total requests, done (তৈরি) vs pending (অপেক্ষায়),
  total students extracted, per-college / per-exam / per-department counts
- For every DONE request, looks up its token via the portal's own
  status.php lock-check (same call the submit form makes) and builds:
    track_url = .../collage-portal/track.php?t=<token>  (status page)
    pdf_url   = .../collage-portal/doc.php?t=<token>&f=pdf
                (TRUE direct PDF download — the same link the track
                page's own download button points to)
- Saves queue-data.csv and queue-stats.json next to this script

Run:  python3 result_nu_queue_stats.py
Needs: requests  (pip install requests)
"""
import csv
import html as html_lib
import json
import re
import sys
import time
from collections import Counter
from pathlib import Path

import requests

BASE = "https://result-nu.site/collage-portal/queue.php"
PORTAL = "https://result-nu.site/collage-portal/"
STATUS_API = "https://result-nu.site/collage-portal/status.php"
TRACK = "https://result-nu.site/collage-portal/track.php?t="
DOC_PDF = "https://result-nu.site/collage-portal/doc.php?t={token}&f=pdf"
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; queue-stats/1.0)"}
BN_DIGITS = str.maketrans("০১২৩৪৫৬৭৮৯", "0123456789")

# Subject name (as shown in the queue) -> code used by status.php.
# Taken from the portal form's own HONOURS_SUBJECTS map.
HONOURS_SUBJECTS = {
    "ACCOUNTING": "25", "ANTHROPOLOGY": "40", "ARABIC": "12",
    "BENGALI": "10", "BIOCHEMISTRY": "29", "BOTANY": "30",
    "CHEMISTRY": "28", "ECONOMICS": "22", "ENGLISH": "11",
    "ENVIRONMENTAL SCIENCE": "44", "FINANCE & BANKING": "24",
    "GEOGRAPHY & ENVIRONMENT": "32", "HISTORY": "15",
    "HOME ECONOMICS": "35", "ISLAMIC HISTORY & CULTURE": "16",
    "ISLAMIC STUDIES": "18", "MANAGEMENT": "26", "MARKETING": "23",
    "MATHEMATICS": "37", "PHILOSOPHY": "17", "PHYSICS": "27",
    "POLITICAL SCIENCE": "19", "PSYCHOLOGY": "34", "SOCIOLOGY": "20",
    "SOIL SCIENCE": "33", "STATISTICS": "36", "ZOOLOGY": "31",
    "LIBRARY AND INFORMATION SCIENCE": "38", "SANSKRIT": "13",
    "SOCIAL WORK / WELFARE": "21",
}
# Queue exam label -> (exam_type, exam code) for status.php
EXAM_MAP = [
    ("অনার্স ১ম", ("honours", "2201")),
    ("অনার্স ২য়", ("honours", "2202")),
    ("অনার্স ৩য়", ("honours", "2203")),
    ("অনার্স ৪র্থ", ("honours", "2204")),
    ("অনার্স সমন্বিত", ("honours", "2205")),
    ("ডিগ্রি ১ম", ("degree", "1101")),
    ("ডিগ্রি ২য়", ("degree", "1102")),
    ("ডিগ্রি ৩য়", ("degree", "1103")),
    ("ডিগ্রি সমন্বিত", ("degree", "1104")),
    ("মাস্টার্স ফাইনাল", ("masters", "3302")),
    ("প্রিলিমিনারি", ("masters", "4301")),
    ("আইসিটি", ("masters", "3303")),
]


def fetch_page(session, page):
    url = BASE if page == 1 else f"{BASE}?page={page}"
    r = session.get(url, headers=HEADERS, timeout=30)
    r.raise_for_status()
    return r.text


def parse_rows(html):
    rows = []
    for tr in re.findall(r"<tr[^>]*>(.*?)</tr>", html, re.S):
        cells = [html_lib.unescape(
                     re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", c)).strip())
                 for c in re.findall(r"<td[^>]*>(.*?)</td>", tr, re.S)]
        if len(cells) >= 5 and cells[0]:
            rows.append({
                "college": cells[0],
                "department": cells[1],
                "exam": cells[2],
                "status": cells[3],
                "time": cells[4],
                "token": "",
                "track_url": "",
                "pdf_url": "",
            })
    return rows


def norm_name(s):
    s = html_lib.unescape(html_lib.unescape(s)).upper()
    return re.sub(r"\s+", " ", re.sub(r"[^A-Z0-9 ]", " ", s)).strip()


def fetch_college_codes(session):
    """College name -> NU college code, from the portal form's datalist
    (options look like 'COLLEGE NAME (1234)')."""
    r = session.get(PORTAL, headers=HEADERS, timeout=30)
    r.raise_for_status()
    codes = {}
    for opt in re.findall(r'<option value="([^"]*\(\d{3,4}\))"', r.text):
        m = re.match(r"^(.*)\((\d{3,4})\)\s*$", html_lib.unescape(opt))
        if m:
            codes.setdefault(norm_name(m.group(1)), m.group(2))
    return codes


def exam_params(exam_label):
    """'অনার্স ১ম বর্ষ 2025' -> ('honours', '2201', '2025') or None."""
    year_m = re.search(r"([০-৯0-9]{4})\s*$", exam_label.strip())
    if not year_m:
        return None
    year = year_m.group(1).translate(BN_DIGITS)
    for label, (etype, ecode) in EXAM_MAP:
        if label in exam_label:
            return etype, ecode, year
    return None


def subject_code(exam_type, department):
    dept = department.strip().upper()
    if exam_type == "honours":
        return HONOURS_SUBJECTS.get(dept)
    if exam_type == "degree":
        return department.strip()  # B.A / B.Sc / B.B.S / B.S.S
    return ""  # masters: no subject


def add_tokens(session, rows):
    """Fill token/track_url for DONE rows via status.php lock-check.
    One call per unique college+department+exam, polite delay,
    stops token lookups entirely on 403/429."""
    done = [r for r in rows if "তৈরি" in r["status"]]
    if not done:
        return 0
    try:
        codes = fetch_college_codes(session)
    except Exception as e:
        print(f"College code list failed ({e}); skipping tokens.",
              file=sys.stderr)
        return 0
    print(f"\nLooking up download tokens for {len(done)} done requests...")
    cache = {}
    found = 0
    for i, r in enumerate(done, 1):
        key = (r["college"], r["department"], r["exam"])
        if key not in cache:
            token = ""
            college_code = codes.get(norm_name(r["college"]))
            params = exam_params(r["exam"])
            if college_code and params:
                etype, ecode, year = params
                subj = subject_code(etype, r["department"])
                if subj is not None:
                    try:
                        resp = session.get(
                            STATUS_API,
                            params={"lock": 1, "exam_type": etype,
                                    "exam": ecode, "year": year,
                                    "college": college_code,
                                    "subject": subj},
                            headers=HEADERS, timeout=30)
                        if resp.status_code in (403, 429):
                            print(f"status.php returned {resp.status_code}; "
                                  "stopping token lookups.",
                                  file=sys.stderr)
                            cache[key] = ""
                            break
                        data = resp.json()
                        if data.get("locked"):
                            token = data.get("token") or data.get("serial") or ""
                    except Exception as e:
                        print(f"Token lookup failed for {key}: {e}",
                              file=sys.stderr)
                    time.sleep(0.3)  # be polite
            cache[key] = token
        r["token"] = cache[key]
        r["track_url"] = TRACK + cache[key] if cache[key] else ""
        r["pdf_url"] = DOC_PDF.format(token=cache[key]) if cache[key] else ""
        if cache[key]:
            found += 1
        if i % 50 == 0:
            print(f"  {i}/{len(done)} checked, {found} tokens so far")
    print(f"Tokens found: {found}/{len(done)} done requests")
    return found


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

    with_token = add_tokens(session, all_rows)

    here = Path(__file__).resolve().parent
    with open(here / "queue-data.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=["college", "department", "exam",
                                          "status", "time", "token",
                                          "track_url", "pdf_url"])
        w.writeheader()
        w.writerows(all_rows)
    stats = {
        "site_total": site_total,
        "rows_collected": len(all_rows),
        "done": len(done),
        "pending": len(pending),
        "students_extracted": students,
        "distinct_colleges": len(by_college),
        "done_with_token": with_token,
        "done_with_pdf": with_token,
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
