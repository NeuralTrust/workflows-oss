# NeuralTrust workflows-oss

Reusable GitHub Actions workflows and composite actions for NeuralTrust's
open-source repositories. They hold no cloud credentials and assume none:
every secret a workflow uses is passed in by the caller, and none is needed
for a pull request from a fork.

## Workflows

| Workflow | What it does |
|---|---|
| [`tests.yml`](.github/workflows/tests.yml) | Lint and test for Go, Python and Node projects, with optional sharding |
| [`sast.yml`](.github/workflows/sast.yml) | Static analysis and dependency checks: gitleaks, gosec, govulncheck, Bandit, pip-audit, njsscan and Trivy |
| [`pr-metadata.yml`](.github/workflows/pr-metadata.yml) | Checks a pull request's title and description conventions |
| [`ai-review.yml`](.github/workflows/ai-review.yml) | A confidentiality gate and an optional quality review of pull requests |
| [`ai-release-bump.yml`](.github/workflows/ai-release-bump.yml) | Picks the next semantic version from the commits since the last release, then tags it and publishes the GitHub release. `type!:` is at least a major release and `feat:` at least a minor one; a model may raise that, never lower it |

Each file starts with a usage comment that lists its inputs and secrets.

## Using them

Pin every reference to a full commit SHA, with the release it belongs to in
a comment, and let Dependabot propose the bumps:

```yaml
jobs:
  tests:
    uses: NeuralTrust/workflows-oss/.github/workflows/tests.yml@<commit-sha> # v1.0.0
    permissions:
      contents: read
    with:
      language: go
      language_version: "1.27"
```

A change here then reaches a repository only through a reviewed bump.

## Changing them

- A reusable workflow runs in the caller's checkout, so it references the
  composite actions by full path
  (`NeuralTrust/workflows-oss/.github/actions/<name>@vX.Y.Z`), never `./`.
  Every such reference names the same release, so a caller pinned to a
  release commit runs that release's actions too.
- Pass inputs and step outputs to shell through `env:`, never by expanding
  `${{ }}` inside `run:`.
- Grant each job only the permissions it needs.

Every pull request runs actionlint, the hygiene check
(`scripts/workflow-hygiene.py`), the unit tests (`tests/`) and zizmor. zizmor runs as a ratchet: the
finding count per file may go down, never up (`.github/zizmor-baseline.json`).

## Releasing

Releases are `vX.Y.Z` tags on `main`, and a tag is never moved.

1. In a pull request, run `scripts/pin-release.sh vX.Y.Z`. It points every
   internal action reference at the new version.
2. Merge it, then tag the merge commit `vX.Y.Z` and publish a release.

## License

[Apache 2.0](LICENSE)
