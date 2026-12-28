# Contributing

Thanks for helping. This project is a small, read-only MCP server for
[Touring CarSelect](https://carselect.touring.be). Please keep it that way: no writes to the site, no
logins, no browser automation.

## Setup

```bash
git clone https://github.com/gjoris/touring-carselect-mcp.git
cd touring-carselect-mcp
uv sync
uv run pytest
```

Requires [uv](https://docs.astral.sh/uv/) and Python ≥ 3.12.

## How we work: TDD and BDD

1. **Start with a failing test.** No production code without a test that fails first.
   - Behaviour a user would notice (search results, filters, errors, car details) goes in a
     Gherkin scenario in `tests/features/*.feature`. Step definitions are in
     `tests/test_features.py`. They run against the fake Carflow Manager API in `tests/fake_api.py`,
     which serves the same JSON envelopes as the real API and applies its filters.
   - Parsers, helpers and edge cases get plain pytest unit tests (`tests/test_*.py`).
   - Use the saved, trimmed API answers in `tests/fixtures`. Tests never hit the network.
2. **Make it pass** with the simplest code, then refactor.
3. **Coverage stays at 100% for lines and branches.** `pytest` enforces it
   (`--cov-branch --cov-fail-under=100`) locally and in CI. Don't use `# pragma: no cover`: test
   the path, or remove it.

## The live site

- Be polite. The client throttles to at least 1 request per second and caches answers. Don't
  lower `TCS_MIN_INTERVAL_S` below 1 or add parallel requests.
- Downloaded content is untrusted. Parse it as JSON or text only; never evaluate, execute or
  render it (dealer remarks contain HTML).
- Live checks are opt-in scripts, not tests:
  - `uv run python scripts/smoke_stdio.py [postcode]`: electric cars within 50 km over stdio.
  - `uv run python scripts/canary.py`: a structure check that doesn't depend on the stock. It also
    runs weekly in GitHub Actions and opens an issue when it fails.
- Any value taken from outside the API needs a source URL in the code and a note in the README.
- Don't put personal data (home address or town, private e-mail) in tests, fixtures, docs or
  commits.

## Commits and pull requests

- Work on a branch, never directly on `main`.
- Commits are [Conventional Commits](https://www.conventionalcommits.org/), atomic and one line:
  `feat: …`, `fix: …`, `test: …`, `docs: …`, `ci: …`, `build: …`, `chore: …`.
- One issue per pull request. Put `Closes #<n>` in the description.
- A PR is merged (rebase merge) only when CI is green. Update the README and the `[Unreleased]`
  section of `CHANGELOG.md` when behaviour changes.

## Releasing

Versions follow [Semantic Versioning](https://semver.org/). Releases are cut from `main`.

1. In a PR, set `version` in `pyproject.toml` (and run `uv lock`). Move the `[Unreleased]`
   entries in `CHANGELOG.md` under a new `## [X.Y.Z] - YYYY-MM-DD` heading.
2. Merge the PR when CI is green.
3. Tag the merge on `main` and push the tag:

   ```bash
   git switch main && git pull --ff-only
   git tag -a vX.Y.Z -m "vX.Y.Z"
   git push origin vX.Y.Z
   ```

4. The `release` workflow then checks that the tag matches `pyproject.toml`, that the tag is on
   `main` and that the changelog has the section. It runs the tests with the coverage gate,
   builds the wheel and sdist with `uv build`, and publishes a GitHub release with those files.
   The changelog section becomes the release notes.

## Reporting issues

Open a GitHub issue with what you searched for, what you expected and what you got. Include
the car id (e.g. `1664726`) where relevant. If the site changed its structure, the canary issue is the
place.
