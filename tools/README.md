# Generic-site development environment

This directory contains an isolated Python environment setup for validating and
testing the Generic-site Jexflow workflows. It does not change Kodi's runtime
environment or install packages into your system Python.

## Requirements

- Python 3.12 or newer
- Git
- An internet connection for the initial dependency installation

Jexflow currently requires Python 3.12 or newer. The dependency revision is
pinned in `requirements-generic.txt` so different setups use the same version.

## Set up the environment

Run this from the repository root:

```bash
bash tools/setup_generic_env.sh
```

The script creates `tools/.venv/` and installs Jexflow there. The virtual
environment is intentionally excluded from Git.

If you have multiple Python versions installed, select one explicitly:

```bash
PYTHON=python3.12 bash tools/setup_generic_env.sh
```

## Run the checks

Activate the environment from the repository root:

```bash
source tools/.venv/bin/activate
```

Validate the schema of every configured Generic workflow (no network requests):

```bash
python tools/validate_generic_configs.py
```

Run the unit tests (these use local fixtures and do not call site APIs):

```bash
python -m unittest discover -s tests -p 'test_generic*.py'
```

Run live end-to-end checks against all enabled Generic sites:

```bash
python tools/check_generic_sites.py
```

The test makes real requests using the known titles in
`plugin.video.vstream/resources/sites/generic/tests/search_cases.json`. For
every enabled site with movie/series search workflows, it checks that known
titles match and then follows one matching movie and one matching series
episode through provider resolution and `provider_play`. It passes only when
the final result contains an HTTP(S) video URL for each applicable media type.
The URL is discovered from the live response; it is not hard-coded.

The test requires an internet connection. It can fail if a site is unavailable,
changes its API/catalogue, or blocks provider resolution. A passing result
confirms the tested paths returned URL-shaped values, but does not guarantee
that a player can stream the media or that all providers work.

Add `--debug` to print matching content URLs, workflow result counts, and
details for the provider/playback path (host names and playback URLs). The
same end-to-end checks run without `--debug`; the option only makes their
intermediate results more verbose. For a series, the test follows the first
returned season and episode.

```bash
python tools/check_generic_sites.py --debug
```

You can also run commands without activating the environment:

```bash
tools/.venv/bin/python tools/validate_generic_configs.py
tools/.venv/bin/python tools/check_generic_sites.py
tools/.venv/bin/python tools/check_generic_sites.py --debug
```

When finished, leave the activated environment with:

```bash
deactivate
```
