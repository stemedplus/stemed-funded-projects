"""Awards from three official, public APIs. Nothing is scraped.

* NSF Award Search API (api.nsf.gov): one query per assistance listing and fiscal year, then each
  award goes to the program whose name pattern matches its funding program (fundProgramName).
* NIH RePORTER API (api.reporter.nih.gov): projects by activity code and notice number.
* USAspending.gov award search (api.usaspending.gov): grants by assistance listing number.

Each fetcher returns plain award records (see `record`). A program whose source fails raises
SourceError, and the build keeps that program's awards from the last published run.
"""
import datetime as dt
import json
import re
import time
from typing import Callable, Dict, Iterable, List, Optional
from urllib.parse import urlencode
from urllib.request import Request, urlopen

USER_AGENT = "STEMEd+ Funded Projects (https://stemedplus.github.io/stemed-funded-projects/; a daily update)"
SUMMARY_CHARS = 600
Opener = Callable


class SourceError(Exception):
    pass


def _get_json(url: str, opener: Opener = urlopen, body: Optional[dict] = None, tries: int = 3) -> dict:
    data = json.dumps(body).encode() if body is not None else None
    headers = {"User-Agent": USER_AGENT, "Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    last = None
    for attempt in range(tries):
        try:
            with opener(Request(url, data=data, headers=headers, method="POST" if data else "GET"), timeout=60) as resp:
                return json.load(resp)
        except Exception as exc:  # noqa: BLE001 - retried, then reported
            last = exc
            time.sleep(2 * (attempt + 1))
    raise SourceError(f"{url.split('?')[0]}: {last}")


def _date(value) -> str:
    """'MM/DD/YYYY', 'YYYY-MM-DD', or 'YYYY-MM-DDT...' -> 'YYYY-MM-DD' (or '')."""
    if not value:
        return ""
    value = str(value)
    m = re.match(r"(\d{2})/(\d{2})/(\d{4})", value)
    if m:
        return f"{m.group(3)}-{m.group(1)}-{m.group(2)}"
    m = re.match(r"(\d{4}-\d{2}-\d{2})", value)
    return m.group(1) if m else ""


def _summary(text: str) -> str:
    text = re.sub(r"<[^>]+>", " ", text or "")
    text = re.sub(r"\s+", " ", text).strip()
    if len(text) <= SUMMARY_CHARS:
        return text
    cut = text[:SUMMARY_CHARS].rsplit(" ", 1)[0]
    return cut + "…"


def first_sentence(text: str, limit: int = 150) -> str:
    """USAspending has no award titles, only descriptions: use the first sentence, cut at a word if long."""
    text = re.sub(r"\s+", " ", text or "").strip()
    m = re.match(r"(.+?[.!?;:])(\s|$)", text)
    first = (m.group(1) if m else text).rstrip(".;:")
    if len(first) <= limit:
        return first
    return first[:limit].rsplit(" ", 1)[0].rstrip(",;: ") + "…"


def _amount(value) -> Optional[int]:
    try:
        return int(round(float(value)))
    except (TypeError, ValueError):
        return None


def record(*, id: str, agency: str, title: str, url: str, institution: str = "", state: str = "",
           pis: Iterable[str] = (), start: str = "", end: str = "", amount=None, summary: str = "",
           funder_program: str = "") -> dict:
    return {"id": id, "agency": agency, "title": re.sub(r"\s+", " ", title or "").strip(), "url": url,
            "institution": (institution or "").strip(), "state": (state or "").strip(),
            "pis": [p for p in (x.strip() for x in pis) if p], "start": _date(start), "end": _date(end),
            "amount": _amount(amount), "summary": _summary(summary), "funder_program": funder_program or ""}


def fiscal_year(iso: str) -> int:
    """Federal fiscal year of a 'YYYY-MM-DD' date (FY2025 = Oct 2024 to Sep 2025)."""
    d = dt.date.fromisoformat(iso[:10])
    return d.year + (1 if d.month >= 10 else 0)


def fiscal_years(since: str, today: dt.date) -> List[tuple]:
    """[(fy, start 'MM/DD/YYYY', end 'MM/DD/YYYY'), ...] one per federal fiscal year since `since`."""
    first = dt.date.fromisoformat(since)
    out = []
    for fy in range(fiscal_year(since), fiscal_year(today.isoformat()) + 1):
        a, b = max(dt.date(fy - 1, 10, 1), first), dt.date(fy, 9, 30)
        out.append((fy, a.strftime("%m/%d/%Y"), b.strftime("%m/%d/%Y")))
    return out


def halves(start: str, end: str) -> List[tuple]:
    """A fiscal-year window split in two, so no single query runs past the API's result limit."""
    a = dt.datetime.strptime(start, "%m/%d/%Y").date()
    b = dt.datetime.strptime(end, "%m/%d/%Y").date()
    mid = dt.date(b.year, 3, 31)
    if not a < mid < b:
        return [(start, end)]
    return [(start, mid.strftime("%m/%d/%Y")), ((mid + dt.timedelta(days=1)).strftime("%m/%d/%Y"), end)]


# ---------- NSF ----------
NSF_API = "https://api.nsf.gov/services/v1/awards.json"
NSF_FIELDS = ("id,title,awardeeName,awardeeStateCode,piFirstName,piLastName,coPDPI,startDate,expDate,"
              "estimatedTotalAmt,fundsObligatedAmt,abstractText,fundProgramName,cfdaNumber")


def _co_pis(value) -> List[str]:
    """NSF lists co-PIs as 'First Last ~000000'."""
    if isinstance(value, str):
        value = [value]
    return [re.sub(r"\s*~\s*\d+\s*$", "", v) for v in (value or [])]


def nsf_awards(cfda: str, windows: List[tuple], opener: Opener = urlopen, pause: float = 0.1) -> List[dict]:
    """Every NSF award under one assistance listing that started inside each (start, end) window."""
    out = []
    for a, b in windows:
        offset = 1
        while True:
            q = {"cfdaNumber": cfda, "startDateStart": a, "startDateEnd": b, "printFields": NSF_FIELDS,
                 "rpp": 25, "offset": offset}
            data = _get_json(f"{NSF_API}?{urlencode(q)}", opener)
            resp = data.get("response") or {}
            notes = resp.get("serviceNotification") or []
            if any(n.get("notificationType") == "ERROR" for n in notes):
                raise SourceError(f"NSF {cfda}: {notes}")
            awards = resp.get("award") or []
            for a_ in awards:
                pis = [f"{a_.get('piFirstName', '')} {a_.get('piLastName', '')}"] + _co_pis(a_.get("coPDPI"))
                r = record(
                    id=f"nsf:{a_['id']}", agency="NSF", title=a_.get("title", ""),
                    url=f"https://www.nsf.gov/awardsearch/show-award/?AWD_ID={a_['id']}",
                    institution=a_.get("awardeeName", ""), state=a_.get("awardeeStateCode", ""), pis=pis,
                    start=a_.get("startDate"), end=a_.get("expDate"),
                    amount=a_.get("estimatedTotalAmt") or a_.get("fundsObligatedAmt"),
                    summary=a_.get("abstractText", ""), funder_program=a_.get("fundProgramName", ""))
                r["listing"] = cfda
                out.append(r)
            if len(awards) < 25:
                break
            offset += 25
            time.sleep(pause)
    return out


# ---------- NIH ----------
NIH_API = "https://api.reporter.nih.gov/v2/projects/search"
NIH_FIELDS = ["ApplId", "ProjectNum", "CoreProjectNum", "ProjectTitle", "AbstractText", "PrincipalInvestigators",
              "Organization", "ProjectStartDate", "ProjectEndDate", "AwardAmount", "OpportunityNumber",
              "ProjectDetailUrl", "FiscalYear"]


def nih_projects(activity: List[str], since: str, today: dt.date, opportunities: Optional[List[str]] = None,
                 opener: Opener = urlopen, pause: float = 1.0) -> List[dict]:
    """NIH projects (one per core project, its latest year) with these activity codes, active or started since."""
    first_fy = dt.date.fromisoformat(since).year + 1
    latest: Dict[str, dict] = {}
    for fy in range(first_fy, today.year + 2):   # one year at a time keeps each query under the API's offset cap
        criteria = {"activity_codes": activity, "fiscal_years": [fy]}
        if opportunities:
            criteria["opportunity_numbers"] = opportunities
        offset = 0
        while True:
            data = _get_json(NIH_API, opener, body={"criteria": criteria, "include_fields": NIH_FIELDS,
                                                    "offset": offset, "limit": 500})
            results = data.get("results") or []
            for p in results:
                core = p.get("core_project_num") or p.get("project_num") or str(p.get("appl_id"))
                if core in latest and (latest[core].get("fiscal_year") or 0) >= (p.get("fiscal_year") or 0):
                    continue
                latest[core] = p
            total = (data.get("meta") or {}).get("total", 0)
            offset += 500
            if not results or offset >= min(total, 14500):
                break
            time.sleep(pause)
    out = []
    for core, p in latest.items():
        org = p.get("organization") or {}
        pis = [x.get("full_name") or f"{x.get('first_name', '')} {x.get('last_name', '')}"
               for x in (p.get("principal_investigators") or [])]
        out.append(record(
            id=f"nih:{core}", agency="NIH", title=p.get("project_title", ""),
            url=p.get("project_detail_url") or f"https://reporter.nih.gov/project-details/{p.get('appl_id')}",
            institution=org.get("org_name", ""), state=org.get("org_state", ""), pis=pis,
            start=p.get("project_start_date"), end=p.get("project_end_date"), amount=p.get("award_amount"),
            summary=p.get("abstract_text", ""), funder_program=p.get("opportunity_number") or ""))
    return out


# ---------- USAspending ----------
USA_API = "https://api.usaspending.gov/api/v2/search/spending_by_award/"
USA_FIELDS = ["Award ID", "Recipient Name", "Description", "Start Date", "End Date", "Award Amount",
              "Awarding Agency", "Awarding Sub Agency", "Place of Performance State Code", "generated_internal_id",
              "CFDA Number"]
AGENCY_OF_LISTING = {"43": "NASA", "11": "NOAA", "66": "EPA", "10": "USDA (NIFA)", "84": "ED"}


def usaspending_awards(listings: List[str], since: str, today: dt.date, keywords: Optional[List[str]] = None,
                       opener: Opener = urlopen, pause: float = 0.5) -> List[dict]:
    filters = {"award_type_codes": ["02", "03", "04", "05"], "program_numbers": listings,
               "time_period": [{"start_date": since, "end_date": today.isoformat()}]}
    if keywords:
        filters["keywords"] = keywords
    out, page = [], 1
    while True:
        data = _get_json(USA_API, opener, body={"filters": filters, "fields": USA_FIELDS, "page": page,
                                                "limit": 100, "sort": "Award Amount", "order": "desc"})
        for a in data.get("results") or []:
            internal = a.get("generated_internal_id") or ""
            award_id = a.get("Award ID") or internal
            text = a.get("Description") or ""
            if text.isupper():
                text = text.capitalize()
            out.append(record(
                id=f"usa:{award_id}", agency=AGENCY_OF_LISTING.get(listings[0].split(".")[0], a.get("Awarding Agency", "")),
                title=first_sentence(text) or award_id,
                url=f"https://www.usaspending.gov/award/{internal}" if internal else "https://www.usaspending.gov/",
                institution=a.get("Recipient Name", ""), state=a.get("Place of Performance State Code") or "",
                start=a.get("Start Date"), end=a.get("End Date"), amount=a.get("Award Amount"),
                summary=text, funder_program=award_id))
        if not (data.get("page_metadata") or {}).get("hasNext"):
            break
        page += 1
        time.sleep(pause)
    return out
