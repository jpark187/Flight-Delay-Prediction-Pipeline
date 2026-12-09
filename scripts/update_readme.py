"""update_readme.py - put the live links, the 'what moves the risk' chart and the queries index into the
README (idempotent: blocks between <!-- name:start --> / <!-- name:end --> markers are replaced).

    python3 scripts/update_readme.py      # reads results/.api_url and results/.dashboard_url
"""
import datetime as dt, os, re

readme = open("README.md").read()
api = open("results/.api_url").read().strip()
dash = open("results/.dashboard_url").read().strip()
when = (dt.date.today() + dt.timedelta(days=7)).isoformat()

def put(text, name, block, anchor_regex, before=False):
    start, end = f"<!-- {name}:start -->", f"<!-- {name}:end -->"
    block = f"{start}\n{block.strip()}\n{end}"
    if start in text:
        return re.sub(re.escape(start) + r".*?" + re.escape(end), lambda m: block, text, flags=re.S)
    m = re.search(anchor_regex, text, flags=re.M)
    if not m:
        raise SystemExit(f"anchor not found for {name}: {anchor_regex}")
    pos = m.start() if before else m.end()
    return text[:pos] + ("\n\n" if not before else "") + block + ("\n\n" if before else "") + text[pos:]

links = f"""
> **Live during grading**
> - **Dashboard:** {dash}
> - **Prediction API:** {api}/docs (interactive) · example: [UA ORD → LGA, 6 PM]({api}/predict?carrier=UA&origin=ORD&dest=LGA&date={when}&dep=18:00) · [health]({api}/health)
>
> Both scale to zero when idle, so the first request after a quiet spell takes a few extra seconds.
"""
drivers = """
## What moves the risk for a traveler

![What moves a flight's risk](docs/drivers.png)

Each row starts from an average flight and changes one thing a traveler would recognise, then
scores both versions with the trained model (`scripts/drivers_chart.py`, numbers in
[results/drivers.csv](results/drivers.csv); also on the dashboard's Model tab). Every other input
is held at its 2018–2023 training average, so the rows show each factor's own effect; real flights
often combine several (storms tend to coincide with busy evening hours).
"""
queries = """
## Queries

The key queries are collected in [queries/](queries/README.md): what each one joins, which engine
runs it (Spark SQL, DuckDB, MongoDB), the job it comes from, and the result it produced, from the
flights × weather join and the rolling windows to the three-way ORD check and the MCP questions.
"""
readme = put(readme, "live-links", links, r"^# .*$")
readme = put(readme, "drivers", drivers, r"^## Architecture", before=True)
readme = put(readme, "queries", queries, r"^## Architecture", before=True)
open("README.md", "w").write(readme)
print("README updated: live links, drivers chart, queries section")
