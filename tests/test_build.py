"""The whole build against stand-in answers from the three APIs (no network)."""
import datetime as dt
import io
import json
import tempfile
import unittest
from pathlib import Path
from urllib.parse import parse_qs, urlparse

from stemed_projects import build, sources

TODAY = dt.date(2026, 12, 7)


def nsf_award(id, prog, title="Middle school mathematics learning", end="09/30/2028", start="08/01/2024"):
    return {"id": id, "title": title, "awardeeName": "State University", "awardeeStateCode": "MI",
            "piFirstName": "Ana", "piLastName": "Lee", "coPDPI": ["Bo Chen ~123456"], "startDate": start, "expDate": end,
            "estimatedTotalAmt": "450000", "abstractText": "<p>Teachers and students in   science classrooms.</p>",
            "fundProgramName": prog}


class Fake:
    """Answers like the APIs; `fail` names hosts that are down."""

    def __init__(self, fail=()):
        self.fail, self.calls = set(fail), []

    def __call__(self, req, timeout=None):
        url = req.full_url
        host = urlparse(url).hostname
        self.calls.append(url)
        if host in self.fail:
            raise OSError("down")
        if host == "api.nsf.gov":  # exact host names, not "contains" (CodeQL: incomplete URL substring sanitization)
            q = parse_qs(urlparse(url).query)
            cfda, start = q["cfdaNumber"][0], q["startDateStart"][0]
            awards = []
            if cfda == "47.076" and start.startswith("10/01/2023"):
                awards = [nsf_award("2400001", "Discovery Research K-12"), nsf_award("2400002", "ITEST"),
                          nsf_award("2400003", "Robert Noyce Teacher Scholarship", end="09/30/2025"),
                          nsf_award("2400004", "Some Unlisted Program"),
                          nsf_award("2400008", "Hist Black Colleges and Univ"), nsf_award("2400009", "Cyberlearn & Future Learn Tech"),
                          nsf_award("2400010", "ECR-EDU Core Research", title="CAREER: How students reason with data"),
                          nsf_award("2400011", "EngEd-Engineering Education"), nsf_award("2400012", "STEM + Computing (STEM+C) Part"),
                          nsf_award("2400013", "Alliances-Minority Participat.")]
            if cfda == "47.074" and start.startswith("10/01/2023"):
                awards = [nsf_award("2400020", "Postdoctoral Research Fellowships in Biology", title="Plant genetics"),
                          nsf_award("2400021", "Genetic Mechanisms", title="Gene regulation")]
            if cfda == "47.050" and start.startswith("10/01/2016"):
                awards = [nsf_award("1700001", "IUSE", title="Field geology for undergraduates", start="11/01/2016", end="10/31/2019")]
            if cfda == "47.041" and start.startswith("10/01/2023"):
                awards = [nsf_award("2400005", "IUSE/PFE: RED"), nsf_award("2400006", "Research Experiences for Teachers"),
                          nsf_award("2400007", "Fluid Dynamics")]
            body = {"response": {"award": awards}}
        elif host == "api.reporter.nih.gov":
            crit = json.loads(req.data)["criteria"]
            results = []
            if crit["fiscal_years"] == [2025]:
                results = [{"appl_id": 1, "core_project_num": "R25GM000001", "project_title": "Biology outreach for youth",
                            "abstract_text": "Science education partnership.", "fiscal_year": 2025,
                            "principal_investigators": [{"full_name": "Kim Park"}],
                            "organization": {"org_name": "Health U", "org_state": "OH"},
                            "project_start_date": "2024-09-01T00:00:00", "project_end_date": "2029-08-31T00:00:00",
                            "award_amount": 250000, "opportunity_number": "PAR-23-137",
                            "project_detail_url": "https://reporter.nih.gov/project-details/1"}]
                if crit.get("opportunity_numbers") is None:
                    results.append(dict(results[0], appl_id=2, core_project_num="R25DA000002", project_title="Addiction research training",
                                        opportunity_number="PAR-24-001"))
            body = {"results": results, "meta": {"total": len(results)}}
        elif host == "api.usaspending.gov":
            f = json.loads(req.data)["filters"]
            rows = []
            if f["program_numbers"] == ["43.008"]:
                rows = [{"Award ID": "80NSSC24M0001", "Description": "SPACE GRANT CONSORTIUM FOR MICHIGAN. THE CONSORTIUM FUNDS FELLOWSHIPS AND TEACHER WORKSHOPS ACROSS THE STATE.", "Recipient Name": "U of M",
                         "Start Date": "2024-03-01", "End Date": "2029-02-28", "Award Amount": 3000000,
                         "Place of Performance State Code": "MI", "generated_internal_id": "ASST_NON_80NSSC24M0001_8000"}]
            if f["program_numbers"] == ["84.305"]:
                rows = [{"Award ID": "R305A240001", "Description": "Fractions intervention for grade 4", "Recipient Name": "Ed U",
                         "Start Date": "2024-07-01", "End Date": "2028-06-30", "Award Amount": 2000000,
                         "Place of Performance State Code": "TX", "generated_internal_id": "ASST_NON_R305A240001_9100"},
                        {"Award ID": "R305A240002", "Description": "Reading comprehension in early grades", "Recipient Name": "Ed U",
                         "Start Date": "2024-07-01", "End Date": "2028-06-30", "Award Amount": 1000000,
                         "Place of Performance State Code": "TX", "generated_internal_id": "ASST_NON_R305A240002_9100"}]
            body = {"results": rows, "page_metadata": {"hasNext": False}}
        else:
            raise OSError(f"unexpected {url}")
        return io.BytesIO(json.dumps(body).encode())


class BuildTests(unittest.TestCase):
    def setUp(self):
        sources.time.sleep = lambda s: None  # no waiting in tests

    def run_build(self, fake, previous=None):
        out = Path(tempfile.mkdtemp())
        return out, build.run(out, previous, TODAY, opener=fake)

    def test_programs_get_their_awards(self):
        out, d = self.run_build(Fake())
        by = {}
        for i in d["items"]:
            by.setdefault(i["program_id"], []).append(i["id"])
        self.assertEqual(by["nsf-drk12"], ["nsf:2400001"])
        self.assertEqual(by["nsf-itest"], ["nsf:2400002"])
        self.assertEqual(by["nsf-ret"], ["nsf:2400006"])
        self.assertEqual(sorted(by["nsf-broadening"]), ["nsf:2400008", "nsf:2400013"])
        self.assertEqual(by["nsf-stemc"], ["nsf:2400012"])
        self.assertEqual(by["nsf-ritel"], ["nsf:2400009"])
        self.assertEqual(by["nsf-career-edu"], ["nsf:2400010"])
        self.assertEqual(sorted(by["nsf-engineering-ed"]), ["nsf:2400005", "nsf:2400011"])
        self.assertNotIn("nsf:2400007", sum(by.values(), []))          # not an education program
        self.assertEqual(by["nsf-edu-other"], ["nsf:2400004"])                       # rest of EDU
        self.assertEqual(by["nsf-other-directorates"], ["nsf:2400020"])              # BIO fellowship, not BIO research
        self.assertEqual(by["nsf-iuse"], ["nsf:1700001"])                            # IUSE run by Geosciences, 2016
        self.assertEqual(d["unmatched_nsf_programs"], {"Some Unlisted Program": 1, "Postdoctoral Research Fellowships in Biology": 1})
        self.assertEqual(by["nih-sepa"], ["nih:R25GM000001"])
        self.assertEqual(by["nih-r25"], ["nih:R25DA000002"])           # SEPA's award is not repeated
        self.assertEqual(by["nasa-space-grant"], ["usa:80NSSC24M0001"])
        self.assertEqual(by["ies-ncer-research"], ["usa:R305A240001"])  # reading award left out: not STEM
        noyce = next(i for i in d["items"] if i["id"] == "nsf:2400003")
        self.assertEqual(noyce["status"], "Ended")
        drk = next(i for i in d["items"] if i["id"] == "nsf:2400001")
        self.assertEqual((drk["start"], drk["state"], drk["pis"], drk["amount"]), ("2024-08-01", "MI", ["Ana Lee", "Bo Chen"], 450000))
        self.assertEqual(drk["summary"], "Teachers and students in science classrooms.")
        self.assertIn("Mathematics", drk["disciplines"])
        sg = next(i for i in d["items"] if i["id"] == "usa:80NSSC24M0001")
        self.assertEqual(sg["title"], "Space grant consortium for michigan")
        self.assertTrue(sg["summary"].endswith("across the state."))
        long = sources.first_sentence("Bay watershed education and training (B-WET) for students in " + "the Gulf region " * 12 + ". More.")
        self.assertTrue(long.endswith("Gulf…") and len(long) <= 151)
        self.assertEqual(sources.first_sentence("Watershed education for youth. Students will plant trees."), "Watershed education for youth")
        self.assertTrue(sg["url"].startswith("https://www.usaspending.gov/award/ASST_NON_"))
        page = (out / "index.html").read_text()
        self.assertIn("Middle school mathematics learning", page)
        self.assertTrue((out / "feeds" / "new.xml").exists() and (out / "projects.js").exists())

    def test_a_failed_agency_keeps_yesterdays_awards(self):
        out, first = self.run_build(Fake())
        out2, d = self.run_build(Fake(fail={"api.reporter.nih.gov"}), previous=str(out / "projects.json"))
        ids = {i["id"] for i in d["items"]}
        self.assertIn("nih:R25GM000001", ids)
        self.assertTrue(any("could not be fetched" in r for r in d["review"]))
        self.assertEqual(len(d["items"]), len(first["items"]))

    def test_fiscal_year_windows(self):
        w = sources.fiscal_years("2015-01-01", TODAY)
        self.assertEqual(w[0], (2015, "01/01/2015", "09/30/2015"))
        self.assertEqual(w[-1], (2027, "10/01/2026", "09/30/2027"))
        self.assertEqual(sources.halves("10/01/2026", "09/30/2027"), [("10/01/2026", "03/31/2027"), ("04/01/2027", "09/30/2027")])

    def test_later_builds_reread_only_recent_years(self):
        out, first = self.run_build(Fake())
        fake = Fake()
        _, d = self.run_build(fake, previous=str(out / "projects.json"))
        windows = {parse_qs(urlparse(u).query)["startDateStart"][0] for u in fake.calls if urlparse(u).hostname == "api.nsf.gov"}
        self.assertEqual(len(windows), 6)                             # two recent years and one older, in halves
        self.assertEqual({i["id"] for i in d["items"]}, {i["id"] for i in first["items"]})   # older awards kept
        self.assertIn("nsf:1700001", {i["id"] for i in d["items"]})

    def test_every_program_is_well_formed(self):
        progs = build.load_programs()["programs"]
        self.assertEqual(len({p["id"] for p in progs}), len(progs))
        for p in progs:
            self.assertIn(p["source"], ("nsf", "nih", "usaspending"), p["id"])


if __name__ == "__main__":
    unittest.main()
