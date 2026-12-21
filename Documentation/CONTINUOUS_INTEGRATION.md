# Continuous integration

Added 26 October 2026 (Asia/Calcutta).

[CI workflow](../.github/workflows/ci.yml) runs on pushes to `main`, pull requests targeting `main`, and manual dispatch. Feature-branch pushes are checked through their PR, avoiding duplicate push/PR runs. There are no path filters, so documentation-only PRs also produce the required checks. Jobs run independently on GitHub-hosted Ubuntu 24.04.

The `Frontend checks` job uses Node.js 24 and runs all commands from `frontend/`. These commands match `frontend/package.json`:

1. `npm ci`, using `frontend/package-lock.json`; npm downloads are cached by the lockfile.
2. `npm run typecheck` and `npm run lint`.
3. `npm run build`.
4. `npm run test:routing`, using the built frontend and isolated HTTP stubs.
5. `npx playwright install --with-deps chromium`.
6. `npm test -- --reporter=line,html --trace=retain-on-failure`, using the normal Playwright configuration on ports 5187/5188.

The CLI enables the HTML reporter and retains traces on failure without changing local Playwright configuration. The HTML report is `frontend/playwright-report/index.html`; screenshots, traces and test state are under `frontend/test-results/`. These paths were confirmed against locally generated output on 26 October 2026. Upload paths resolve from the repository root; shell commands run from `frontend/`.

The `Backend adapter checks` job uses Python 3.12, installs `backend/requirements.lock.txt` and runs `python -m unittest discover -s backend/tests -p "test_*.py" -v` from the repository root. The adapter suite uses temporary evidence storage, mocked database connections and an isolated HTTP stub. It does not validate real PostgreSQL persistence, migrations or deployed APIs.

The `Chatbot unit checks` job uses Python 3.12 and installs only [requirements-ci.txt](../Chatbot/requirements-ci.txt). From `Chatbot/` it runs:

```sh
python -m pytest -q -p no:cacheprovider tests/test_capability_registry.py tests/test_query_normalizer.py tests/test_query_router.py
```

This explicit subset covers capability contracts and deterministic query normalization/routing without retrieval libraries, downloaded models or database bootstrap. Full Chatbot API, evidence/workflow, retrieval and browser coverage remain separate. Broaden this job only after those tests have reproducible isolated prerequisites; the full suite's current setup is in [Chatbot testing](../Chatbot/README.md#-testing).

No repository secrets are required. The frontend suite supplies blank/invalid map keys and mocks service responses. Live Google/LunchBox checks, database integration, drone processing, training and deployment are outside this workflow's coverage.

All actions are pinned to full commit SHAs. On 26 October 2026, authenticated GitHub REST `git/ref/tags` lookups confirmed that the official tags resolve directly to these commits:

| Action | Verified tag | Pinned commit |
| --- | --- | --- |
| [actions/checkout](https://github.com/actions/checkout) | `v7` | `3d3c42e5aac5ba805825da76410c181273ba90b1` |
| [actions/setup-node](https://github.com/actions/setup-node) | `v7` | `949feb2413d6458794dcd2491c4babbbce0c15c1` |
| [actions/upload-artifact](https://github.com/actions/upload-artifact) | `v7` | `cf430e030ddbb5b0abf93d22962f4752f3646cd9` |
| [actions/setup-python](https://github.com/actions/setup-python) | `v6` | `ece7cb06caefa5fff74198d8649806c4678c61a1` |

When updating actions, verify their official tag-to-commit mapping and update both SHA and version comment. Full commit pinning follows [GitHub's security guidance](https://docs.github.com/en/actions/reference/security/secure-use).

The workflow grants read access to repository contents, disables persisted checkout credentials, cancels superseded runs for the same branch or pull request, and limits the frontend job to 20 minutes and each Python job to 10 minutes. Browser HTML reports, failure screenshots and retained failure traces are uploaded as `frontend-browser-results` for seven days, including on test failure. No production bundle or private evidence is uploaded.

After committing and pushing the workflow and its referenced source/tests, inspect **Actions → CI** in GitHub. Manual **Run workflow** becomes available once the workflow is on the default branch. If repository policy disables Actions or these official actions, a repository administrator must enable them.

**Merge enforcement is blocked by the current GitHub plan.** On 26 October 2026, the API confirmed admin access and default branch `main`, but both ruleset and branch-protection reads returned HTTP 403: “Upgrade to GitHub Pro or make this repository public to enable this feature.” No remote protection settings were changed. GitHub documents [plan availability for protected branches](https://docs.github.com/en/rest/branches/branch-protection); for this organization-owned private repository, use a plan supporting private-repository protection, such as GitHub Team. The repository's visibility has not been changed.

[main-ruleset.json](../.github/main-ruleset.json) is a prepared API payload, not an applied rule. It requires PRs into `main`, all three check names above, and testing against the latest `main`, with no bypass actors. It adds no mandatory approval count. After the plan supports enforcement and the workflow has produced its checks on a PR, inspect existing rulesets first, then create this rule if an equivalent rule does not already exist:

```sh
gh api repos/KBTCOE-ARSHA/Mosquito_Risk_Intelligence_System/rulesets
gh api --method POST repos/KBTCOE-ARSHA/Mosquito_Risk_Intelligence_System/rulesets --input .github/main-ruleset.json
gh api repos/KBTCOE-ARSHA/Mosquito_Risk_Intelligence_System/rules/branches/main
```

Run these from the repository root with repository administration permission. Preserve existing rules; update an equivalent ruleset by ID instead of creating duplicates. Verify that the final read lists the required checks and PR rule. Until that succeeds, CI results are informational and merging is not gated by this change.

Use the commands above locally to reproduce failures. Local Windows results do not establish that the hosted Ubuntu workflow has passed; the first GitHub run verifies that environment.

Validation for this follow-up on 26 October 2026: six isolated backend adapter tests and 34 Chatbot unit tests passed on Python 3.12. The Chatbot subset was also checked in a clean environment containing only its CI dependencies. Workflow YAML, ruleset JSON and check-name alignment were checked locally. The preceding frontend addition passed typecheck, lint, build, routing and 38 browser tests; these frontend results were not rerun for this workflow-only follow-up. No hosted workflow or branch enforcement result is claimed.

The workflow follows the official [Node.js action setup](https://github.com/actions/setup-node) and [Playwright CI guidance](https://playwright.dev/docs/ci).
