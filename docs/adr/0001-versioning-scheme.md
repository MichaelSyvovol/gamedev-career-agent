---
status: accepted
date: 2026-12-06
decision-makers: Michael Syvovol (owner)
---

# Versioning scheme

## Context and Problem Statement

Career Hunter (`career-hunter`) is a Claude Code plugin shipped from `.claude-plugin/plugin.json` (version 0.2.0) and listed in a local marketplace manifest (`.claude-plugin/marketplace.json`, no version field). It has one tag, `v0.2.0` (release-please release PR #6 for 0.3.0 is open), and CI with release-please, a PR-title check and a CI workflow. Consumers install it as a plugin, so Claude Code resolves its version and any plugin dependency by tag. Which scheme identifies and controls its releases?

## Decision Drivers

* Plugin consumers and any dependent plugin break if a release is unmarked or mis-tagged
* Anthropic's plugin rules: SemVer, dependency tags `{plugin-name}--v{version}`, version in `plugin.json` only
* Releases only through an owner-merged release PR
* One version source; the audit fails on any drift

## Considered Options

* SemVer, plugin tag format, release-please `simple` (decision-matrix row 1)
* CalVer (`YYYY.MM.PATCH`)
* Status quo: SemVer with plain `v{version}` tags

## Decision Outcome

Chosen option: "SemVer, plugin tag format, release-please `simple`", because Anthropic's plugins reference says plugin versions follow SemVer, and plugin dependencies resolve release tags named `{plugin-name}--v{version}` ([plugins reference](https://code.claude.com/docs/en/plugins-reference), [plugin dependencies](https://code.claude.com/docs/en/plugin-dependencies)).

| Field | Value |
|---|---|
| Product type | Claude Code plugin (matrix row 1) |
| Scheme | semver |
| Tag format | {name}--v{version} |
| release-please release-type | simple |
| Version source | `.claude-plugin/plugin.json`, `$.version` |
| Breaking-change detector | plugin-surface |
| Start version | 0.2.0 (current released version) |
| Other versioned surfaces | none |

### Consequences

* Good, because dependent plugins can resolve `career-hunter--v0.2.0`-style tags and the bump comes from Conventional Commits.
* Bad, because the existing tag `v0.2.0` does not match the new format: later tags use `career-hunter--vX.Y.Z`, and release-please needs its tag options configured (setup step).
* Bad, because PR titles must stay Conventional Commits and the plugin-surface detector sets the minimum bump.
* Neutral, because the version already lives in one manifest.
* Neutral, because the owner accepted this option on 2026-12-06 (tag format option (a)), keeping the 0.x sequence: the next release continues from 0.2.0.

### Confirmation

The release-steward audit runs on every PR and in the release workflow; the guard hook blocks hand-made version edits and tags.

## Pros and Cons of the Options

### SemVer, plugin tag format, release-please `simple`

* Good, because it is the host's own rule and release-please already runs here.
* Bad, because the tag format changes from the one in use.

### CalVer (`YYYY.MM.PATCH`)

* Good, because it fits fixed-calendar releases.
* Bad, because release-please has no CalVer strategy (unverified), so it needs a second tool and loses the commit-derived bump.

### Status quo: SemVer with `v{version}` tags

* Good, because no tag migration.
* Bad, because dependency resolution for plugins expects `{plugin-name}--v{version}`.

## Standards

| Source | Rule | How this project meets it |
|---|---|---|
| ISO/IEC/IEEE 12207 Configuration Management | Versions are configuration items under a defined process | setup (release-please is the only writer); guard blocks hand edits |
| IEEE 828; ISO 10007 identification | One identifier per release, all places agree | audit `manifest-mismatch`, `tag-mismatch` |
| IEEE 828; ISO 10007 change control | Changes described and approved | audit `title-format`; squash-only merge; owner merges release PR |
| IEEE 828; ISO 10007 status accounting | Record shows what changed | audit `changelog-missing`; release-please writes CHANGELOG.md |
| IEEE 828; ISO 10007 audit | Releases checked against records | audit on every PR; `tag-order` |
| SemVer 2.0.0 item 1 | Declare a public API | `plugin-surface` detector |
| SemVer 2.0.0 items 2, 11 | Numeric precedence; versions only increase | audit `tag-order`, `tag-mismatch` |
| SemVer 2.0.0 item 3 | Released contents never modified | guard (released changelog sections, tags) |
| SemVer 2.0.0 item 4 | `0.y.z` is initial development | setup `bump-minor-pre-major: true` |
| SemVer 2.0.0 item 8 | Incompatible change is major | audit `bump-too-small` |
| Claude Code plugins/manifest reference | SemVer; `version` in `plugin.json` | setup `extra-files`; audit `manifest-mismatch` |
| Claude Code plugin dependencies | Tags `{plugin-name}--v{version}` | setup release-please tag options |
| NIST SP 800-218 SSDF 1.1 | Traceable, revertible releases | setup; `release` skill |

## Not adopted yet (v2)

* CRA security-only backport lines: security updates separate from functionality updates (EU Cyber Resilience Act Annex I, obligations from 2027-12-11).
* SBOM generation per release.
* SLSA build provenance.
