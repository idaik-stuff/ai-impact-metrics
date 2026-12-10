# AI impact metrics

Measures the impact of AI on a software team. Skills collect, classify and explain. Scripts compute.

- Run scripts from the repository root. Python 3.12 or later, standard library only.
- No model produces a number. If you need a new metric, add it to `scripts/compute.py` with a test.
- Data enters the database only through `scripts/ingest.py`, which redacts it. Never write to `data/` another way.
- `demo` and `live` are separate databases. Never mix them.
- Team level only. Never report on, rank or compare people.
- Tests: `python -m unittest discover -s tests`
