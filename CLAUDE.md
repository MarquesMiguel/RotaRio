# RotaRio

Map of exposure to recorded shootings along Rio de Janeiro bus lines, with search for direct lines between two points.

## Commands

```bash
uv sync                  # install
uv run ruff check .      # lint
uv run ruff format .     # format (CI runs it with --check)
uv run pytest            # test
```

## Language

- Code, comments, docs, commits and PRs in English. Website text in Portuguese.
- Exception: the contribution guide, the code of conduct, the security text, the issue forms and the issues are in Portuguese, so that people who ride the bus can help without knowing English.
- Reply in the language the person writes in. Use plain words, explain what you are doing and why, and ask before important decisions.

## Risk wording

- Say "recorded exposure" ("exposição registrada"), shown in relative bands.
- Never say "safe route" or give a chance of being shot. A record is not the same as an occurrence.
- Why: coverage is uneven, so more records can mean more reporting, not only more shootings. The map must not stigmatize favelas.
- Write about victims and neighborhoods with respect and without sensationalism. Never label a place "dangerous".

## Honesty

- Say what was not checked and what failed. Report poor results as plainly as good ones.
- Never invent numbers, sources or results.

## Data and privacy

- Only small, aggregated files may go to git or the website. Raw data, shooting points and victim data never do. Raw data lives in `data/`, which git ignores.
- Every published source shows its credit and date.
- User location goes in the request body, never in the URL, and is never stored or logged.
- Credentials live only in the local `.env`, which each contributor fills in. Never ask for them in chat or print them.

## Tests

1. Expected results come from outside the code: an official number, a hand calculation or a real case confirmed by someone who knows it. Never copy them from the code's output.
2. Before coding logic, show a short table of cases (situation, expected result, source) and get the maintainer's approval.
3. Write the test first and see it fail for the right reason. If an approved test fails later, fix the code. Changing an expected result needs the maintainer's approval.
4. Write few tests, only where a mistake would mislead a user. No coverage target; do not test libraries.
5. For direct-line search, the risk model and trip-segment risk, a separate agent also writes tests from the spec and the approved cases, without seeing the code.

Exploration notebooks are exempt from rule 3.

## Workflow

- One branch and one PR per stage. Never commit directly to `main`.
- Before opening a PR: checks pass, `/code-review` is done and a person has read the full diff.
- When changes are ready to read, end with a short plain-language summary of the diff: what changed in each file and why, and what was not tested. It helps the person read the full diff; it does not replace it.
- PRs are squash-merged by the maintainer. Record the stage's decisions in the PR description.
- Start simple: add a tool or dependency only for a concrete need.
