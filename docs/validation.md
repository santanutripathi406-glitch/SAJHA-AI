# Validation record

The following checks were run against the source files in this package during preparation:

| Check | Result |
|---|---|
| Backend automated tests | 9 passed |
| Python module compilation | Passed |
| Frontend JSX / JavaScript syntax parsing | Passed |
| Buyer → entrepreneur → partner → delivery smoke test | Passed in a separate temporary SQLite database |
| Requirement revision after capacity rejection | Passed in a separate temporary SQLite database |
| Vite production build | Not verified: npm registry DNS resolution failed while installing packages (`EAI_AGAIN`) |
| Live Anthropic API call | Not verified: no live API key was supplied; mocked integration test passed |
| PostgreSQL deployment | Not verified; SQLite used for tests |

Run the frontend verification locally:

```powershell
cd frontend
npm install
npm run build
```

Run the backend tests locally from the project root:

```powershell
py -m pytest -q
```

A passing test suite and local build do not make this prototype production-ready. Verify credentials, configuration, demo data and all workflows on the machine/network used for the hackathon demonstration.
