#!/usr/bin/env python
"""Validate generic-site Jexflow workflows without starting Kodi."""

import json
import os
import sys

from jexflow.config import ConfigLoader


ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CONFIG_DIR = os.path.join(
    ROOT, 'plugin.video.vstream', 'resources', 'sites', 'generic'
)
SITE_CONFIG_DIR = os.path.join(CONFIG_DIR, 'sites')


def main():
    validated = 0
    for filename in sorted(os.listdir(SITE_CONFIG_DIR)):
        if (
            not filename.lower().endswith('.json')
            or filename.startswith(('_', '.'))
        ):
            continue
        path = os.path.join(SITE_CONFIG_DIR, filename)
        with open(path, 'r') as site_file:
            site = json.load(site_file)
        site_id = site.get('id', os.path.splitext(filename)[0])

        for media_type, workflow in site.get('workflows', {}).items():
            ConfigLoader.load_from_dict(workflow, base_dir=SITE_CONFIG_DIR)
            print('OK: %s / %s (%s)' % (site_id, media_type, filename))
            validated += 1

    print('Validated %s Jexflow workflow(s).' % validated)
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main())
    except Exception as error:
        print('Generic config validation failed: %s' % error, file=sys.stderr)
        sys.exit(1)
