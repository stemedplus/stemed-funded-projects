# Runbook

**A program shows 0 awards.** Look at the "For maintainers" box on the site or the build log. For NSF
programs, compare the program's `names` pattern with the NSF program names listed as unclaimed. For
USAspending programs, open https://www.usaspending.gov/search, filter by the assistance listing, and
check that awards exist and what words their descriptions use; adjust `match`, `keywords`, or `listings`.

**An agency's API is down.** Nothing to do: yesterday's awards stay up and the next daily run retries.
Run the workflow by hand (Actions > Update and publish > Run workflow) to retry sooner.

**A program is renamed or replaced.** Add the new name to its `names` or `match` pattern, or add a new
entry. Old awards keep their program.

**The first publish.** Settings > Pages > Source: GitHub Actions, once.
