# Contributing to SectorDrifter

Use Python 3.12 or later. The runtime has no third-party dependencies. For the
curated source repository, install pytest as a development tool and run:

```sh
python -m pip install "pytest>=8,<10"
python -m pytest -p no:cacheprovider -q
python scripts/package_plugin.py --output-dir dist
```

The public source snapshot contains SWN and packaging regressions. Historical
reports of a 1,715-test development checkout also include retained upstream
tests; do not assume the curated snapshot has the same test count.

For Python edits, use Black at 79 columns on the changed files before testing.
Keep the portable and compatibility manifests, release-policy version and README
release candidate synchronized. Build release ZIPs with `package_plugin.py`;
check their content against the reviewed per-file inventory.

Use synthetic fixtures. Keep real campaigns, full GM ZIPs, credentials, personal
paths, generated media and local scanner reports out of issues and commits.
Report vulnerabilities through the private contact in SECURITY.md. Preserve
upstream attribution and the distinction between MIT software and source-game
content. Consult CONTENT_LICENSES.md before adding rules prose, setting material
or third-party assets.
