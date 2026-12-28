"""Jexflow configuration loader and runner, independent from Kodi."""

import copy
import json
import os


CONFIG_DIR = os.path.abspath(
    os.path.join(os.path.dirname(__file__), '..', 'sites', 'generic')
)
SUPPORTED_MEDIA_TYPES = ('movies', 'series')


class JexflowUnavailableError(Exception):
    """Raised when Jexflow is not installed or cannot be imported."""


def _site_config_paths(config_dir):
    sites_dir = os.path.join(config_dir, 'sites')
    if not os.path.isdir(sites_dir):
        return []
    return [
        os.path.join(sites_dir, filename)
        for filename in sorted(os.listdir(sites_dir))
        if (
            filename.lower().endswith('.json')
            and not filename.startswith(('_', '.'))
        )
    ]


def load_site_configs(config_dir=None):
    """Load each site's standalone configuration file."""
    config_dir = config_dir or CONFIG_DIR
    site_configs = []
    for path in _site_config_paths(config_dir):
        with open(path, 'r') as site_file:
            site = json.load(site_file)
        site.setdefault('id', os.path.splitext(os.path.basename(path))[0])
        site_configs.append(site)
    return site_configs


def _load_workflows(media_type, config_dir, on_error=None):
    if media_type not in SUPPORTED_MEDIA_TYPES:
        raise ValueError('Unsupported generic search type: %s' % media_type)

    workflows = []
    for path in _site_config_paths(config_dir):
        source_id = os.path.splitext(os.path.basename(path))[0]
        source = {'id': source_id, 'label': source_id}
        try:
            with open(path, 'r') as site_file:
                source = json.load(site_file)
            source.setdefault('id', source_id)
            source.setdefault('label', source['id'])
        except Exception as error:
            # Keep a malformed site file from blocking other configured sites.
            if on_error:
                on_error(source, error)
            continue

        if not source.get('enabled', False):
            continue

        workflow = source.get('workflows', {}).get(media_type)
        if workflow:
            workflows.append((source, workflow))

    return workflows


def _get_scraper_class():
    try:
        from jexflow import Scraper
    except Exception:
        raise JexflowUnavailableError(
            'Jexflow could not be imported. Install it in the Python environment '
            'used by vStream.'
        )
    return Scraper


def _run_workflow(workflow, variables, scraper_class, include_dir=None):
    config = copy.deepcopy(workflow)
    config_variables = config.setdefault('variables', {})
    for key, value in variables.items():
        if value is not None:
            config_variables[key] = str(value)
    if include_dir:
        for step in config.get('steps', []):
            include_path = step.get('include')
            if include_path and not os.path.isabs(include_path):
                step['include'] = os.path.abspath(
                    os.path.join(include_dir, include_path)
                )
    return scraper_class(config).run()


def run_site_workflow(
    site_id,
    workflow_name,
    variables=None,
    scraper_class=None,
    config_dir=None,
    on_error=None,
):
    """Run one named workflow belonging to one enabled site config."""
    config_dir = config_dir or CONFIG_DIR
    source = {'id': site_id, 'label': site_id}
    try:
        for path in _site_config_paths(config_dir):
            fallback_id = os.path.splitext(os.path.basename(path))[0]
            try:
                with open(path, 'r') as site_file:
                    configured_site = json.load(site_file)
                configured_site.setdefault('id', fallback_id)
            except Exception as error:
                if on_error:
                    on_error({'id': fallback_id, 'label': fallback_id}, error)
                continue

            if configured_site.get('id') != site_id:
                continue
            source = configured_site
            break
        else:
            return []

        if not source.get('enabled', False):
            return []
        workflow = source.get('workflows', {}).get(workflow_name)
        if not workflow:
            return []

        scraper_class = scraper_class or _get_scraper_class()
        return _run_workflow(
            workflow,
            variables or {},
            scraper_class,
            include_dir=os.path.join(config_dir, 'sites'),
        )
    except Exception as error:
        if on_error:
            on_error(source, error)
        return []


def encode_query(query):
    # Jexflow templates do not URL-encode values themselves; search URLs use
    # the standard application/x-www-form-urlencoded encoding.
    try:
        from urllib.parse import quote_plus
    except ImportError:  # Python 2 Kodi compatibility; Jexflow itself needs Python 3.12+.
        from urllib import quote_plus
    return quote_plus(query)


def search(media_type, query, scraper_class=None, config_dir=None, on_error=None):
    """Run all enabled workflows for a media type and return normalized records.

    Each workflow's last step is expected to return dictionaries containing at
    least ``title`` and ``url``. ``poster``, ``year`` and ``description`` are
    optional fields used by the Kodi adapter.
    """
    if not query:
        return []

    config_dir = config_dir or CONFIG_DIR
    workflows = _load_workflows(media_type, config_dir, on_error)
    if not workflows:
        return []

    scraper_class = scraper_class or _get_scraper_class()
    encoded_query = encode_query(query)
    results = []

    for source, workflow in workflows:
        try:
            for item in _run_workflow(
                workflow,
                {'query': encoded_query, 'query_text': query},
                scraper_class,
                include_dir=os.path.join(config_dir, 'sites'),
            ):
                if not isinstance(item, dict):
                    continue
                results.append({
                    'source_id': source.get('id', 'unknown'),
                    'source_name': source.get('label', source.get('id', 'Generic')),
                    'item': item,
                })
        except Exception as error:
            # A broken configuration or unavailable source should not prevent
            # other configured sites from returning their results.
            if on_error:
                on_error(source, error)

    return results
