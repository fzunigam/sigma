---
name: release
description: Prepare and publish a Sigma release (vX.Y.Z) via PR to protected main, tag push, and local macOS app reinstall.
---

# Release Sigma (`vX.Y.Z`)

`main` is protected: never commit or push directly to `main`. Every release goes through a pull request with passing CI checks (`test (macos-latest)` and `test (windows-latest)`).

## 1. Prepare a release branch from `origin/main`

```bash
git fetch origin
git checkout -b release/vX.Y.Z origin/main
```

## 2. Bump version & update changelog

1. Update `version = "X.Y.Z"` in `pyproject.toml`.
2. Update `__version__ = "X.Y.Z"` in `src/sigma/__init__.py`.
   (`Sigma.spec` and `scripts/sigma.iss` read the version from there automatically.)
3. In `CHANGELOG.md`, move entries under `## [Unreleased]` into `## [X.Y.Z] - YYYY-MM-DD` with today's date, leaving an empty `## [Unreleased]` header above it.

## 3. Verify locally before opening the PR

Run the full check suite (matches CI):

```bash
make check
```

Also follow `.claude/skills/verify/SKILL.md` if any runtime or UI behavior changed, using synthetic data only.

## 4. Commit, push branch, and merge PR

```bash
git add pyproject.toml src/sigma/__init__.py CHANGELOG.md
git commit -m "chore: release vX.Y.Z"
git push -u origin release/vX.Y.Z
gh pr create --title "Release vX.Y.Z" --body "Bump version to X.Y.Z and update CHANGELOG.md."
```

Wait until both required checks (`test (macos-latest)` and `test (windows-latest)`) pass, then merge the PR into `main`.

## 5. Tag `main` to trigger GitHub Release

```bash
git checkout main
git pull --ff-only origin main
git tag vX.Y.Z
git push origin vX.Y.Z
```

`.github/workflows/release.yml` builds macOS (`Sigma-AppleSilicon.app.zip`) and Windows (`Sigma-Setup.exe`, `Sigma-Windows-x64.zip`) in parallel and creates the GitHub Release.

## 6. Rebuild and install the local macOS app

Rebuild and replace `/Applications/Sigma.app` so the local copy matches the tag:

```bash
make app
```

Then drag/replace `dist/Sigma.app` into `/Applications/Sigma.app`. User settings (`~/Library/Application Support/Sigma/settings.json`) and the chosen `.db` live outside the `.app` bundle, so reinstalling preserves both the database path and theme.
