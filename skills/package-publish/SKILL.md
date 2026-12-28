---
name: package-publish
description: Publish a package to PyPI or npm.
triggers: publish to pypi, publish npm package, release my package
tools: make_pyproject, bump_version, git_release_notes
category: Python and backend
---

1. Name free? readme and licence there?
2. Build, install it in a clean place, run it.
3. Use trusted publishing or a token limited to the package.
4. Versions cannot be reused; tag the same commit.
