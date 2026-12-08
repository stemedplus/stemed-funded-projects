# STEMEd+ Funded Projects

**https://stemedplus.github.io/stemed-funded-projects/**

A searchable list of federally funded projects in STEM+ teaching, learning, and education research,
from NSF, NIH, NASA, NOAA, EPA, USDA, and the U.S. Department of Education. Researchers can see who is
working on what, where, and with which program: to find collaborators, read what has been funded
before writing a proposal, or see what is happening in their state. For open calls to apply to, see
[STEMEd+ Funding](https://stemedplus.github.io/stemed-funding/).

Part of [STEMEd+ Commons](https://stemedplus.org/).

## Where the awards come from

We do not scrape the web. Every award comes from an official public API offered for this use:

| Source | Agencies | How awards are selected |
| --- | --- | --- |
| [NSF Award Search API](https://resources.research.gov/common/webapi/awardapisearch-v1.htm) | NSF | Assistance listing 47.076 (STEM Education), plus 47.041 and 47.070 for engineering education and RET, one fiscal year at a time; each award goes to a program by its funding program name. |
| [NIH RePORTER API](https://api.reporter.nih.gov/) | NIH | R25 awards; SEPA by its notice numbers. One record per project, its latest year. |
| [USAspending.gov API](https://api.usaspending.gov/) | NASA, NOAA, EPA, USDA NIFA, ED and IES | Grants by assistance listing number, narrowed by words in the description or, for IES, by the competition in the award number (R305A, R324A, ...). |

The programs and their rules are in [`config/programs.yml`](config/programs.yml), one entry for each
row of the STEMEd+ review sheet. Awards that started on or after the `since` date there are listed.
Department of Education awards are kept only when their title or summary names a STEM+ field.
Disciplines and topics come from the shared STEMEd+ categories, matched against each award's title
and summary.

## How it updates

`.github/workflows/update.yml` runs every day: it runs the tests, fetches every program's awards,
and publishes `output/` to GitHub Pages. If one agency's API fails, that agency's awards from the
published `projects.json` are kept and a note appears under "For maintainers" at the bottom of the
page. That box also lists NSF STEM Education program names that no program on the list claims, so
new or renamed programs are easy to spot.

## Run it yourself

```
pip install -r requirements.txt
python -m unittest discover -s tests -t .
python -m stemed_projects --out output                 # fetches from the three APIs
python -m stemed_projects --out output --offline --previous output/projects.json
```

## Add a program

Add an entry to `config/programs.yml` (see the comments at the top), or
[suggest a program](https://github.com/stemedplus/stemed-funded-projects/issues/new?template=suggest_program.yml).

## License

Code: MIT. Award data is federal public data from the agencies named above.
