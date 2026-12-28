---
name: release-process
description: Release a new version.
triggers: release a new version, make a release, version bump
tools: bump_version, git_release_notes, git_tag_version, run_tests
category: Python and backend
---

1. Tests green on a clean checkout.
2. Breaking major, feature minor, fix patch.
3. Notes written for users, grouped, with upgrade steps.
4. Tag, build from the tag, smoke test the real download.
