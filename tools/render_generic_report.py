#!/usr/bin/env python3
"""Render the Generic-site health JSON report as a static HTML dashboard."""

import argparse
from datetime import datetime
import html
import json
import os


STATUS_LABELS = {
    'passed': 'OK',
    'failed': 'Échec',
    'not_tested': 'Non testé',
    'not_configured': 'Non configuré',
}


def _escape(value):
    if value in (None, ''):
        return '—'
    return html.escape(str(value))


def _status(value):
    label = STATUS_LABELS.get(value, value or '—')
    css_class = {
        'passed': 'passed',
        'failed': 'failed',
        'not_tested': 'muted',
        'not_configured': 'muted',
    }.get(value, 'muted')
    return '<span class="status %s">%s</span>' % (
        css_class,
        html.escape(label),
    )


def _change_note(label, change, failure_since):
    if change == 'new' and failure_since:
        return '%s : premier échec observé le %s' % (
            label, _escape(failure_since)
        )
    if change == 'regression':
        return '%s : nouvel échec depuis le %s' % (
            label, _escape(failure_since)
        )
    if change == 'still_failed':
        return '%s : en échec depuis le %s' % (
            label, _escape(failure_since)
        )
    if change == 'recovered':
        return '%s : rétablie' % label
    return ''


def render(report):
    generated_at = report.get('generated_at', '')
    try:
        formatted_date = datetime.fromisoformat(generated_at).strftime(
            '%d/%m/%Y à %H:%M UTC'
        )
    except (TypeError, ValueError):
        formatted_date = generated_at or 'Date inconnue'

    rows = []
    for provider_id, provider in sorted(report.get('providers', {}).items()):
        label = provider.get('label') or provider_id
        for media_type in ('movies', 'series'):
            result = provider.get('media', {}).get(media_type, {})
            metadata = result.get('metadata', {})
            if media_type == 'movies':
                details = 'Année : %s' % _escape(metadata.get('year'))
            else:
                details = 'Saison : %s · Épisode : %s' % (
                    _escape(metadata.get('season')),
                    _escape(metadata.get('episode')),
                )
                if metadata.get('episode_title'):
                    details += '<br>Épisode : %s' % _escape(
                        metadata.get('episode_title')
                    )

            title = _escape(metadata.get('title'))
            language = _escape(metadata.get('language'))
            quality = _escape(metadata.get('quality'))
            if metadata.get('year') and media_type == 'series':
                details += '<br>Année : %s' % _escape(metadata.get('year'))
            if metadata.get('host'):
                details += '<br>Hôte : %s' % _escape(metadata.get('host'))

            evolution = [
                _change_note(
                    'Recherche',
                    result.get('search_change'),
                    result.get('search_failure_since'),
                ),
                _change_note(
                    'Lecture',
                    result.get('playback_change'),
                    result.get('playback_failure_since'),
                ),
            ]
            if not any(evolution):
                evolution.append(
                    _change_note(
                        'Parcours complet',
                        result.get('change'),
                        result.get('failure_since'),
                    )
                )
            evolution = '<br>'.join(note for note in evolution if note) or '—'

            rows.append(
                '<tr>'
                '<th scope="row">%s<br><small>%s</small></th>'
                '<td>%s</td>'
                '<td>%s</td>'
                '<td>%s</td>'
                '<td>%s<br>%s<br>%s</td>'
                '<td>%s</td>'
                '</tr>'
                % (
                    _escape(label),
                    _escape(provider_id),
                    'Film' if media_type == 'movies' else 'Série',
                    _status(result.get('search')),
                    _status(result.get('playback')),
                    title,
                    details,
                    'Langue : %s · Qualité : %s' % (language, quality),
                    evolution,
                )
            )

    if not rows:
        rows.append('<tr><td colspan="6">Aucun provider activé.</td></tr>')

    return """<!doctype html>
<html lang="fr">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>État des providers Generic vStream</title>
  <style>
    :root { color-scheme: light dark; font-family: system-ui, sans-serif; }
    body { margin: 2rem auto; padding: 0 1rem; max-width: 1200px; }
    h1 { margin-bottom: .3rem; }
    .date, .note { color: #777; }
    .note { margin: 1.2rem 0; }
    .table-wrap { overflow-x: auto; }
    table { border-collapse: collapse; width: 100%%; }
    th, td { border: 1px solid #8886; padding: .65rem; text-align: left; }
    thead { background: #8882; }
    th { min-width: 95px; }
    td:last-child { min-width: 150px; }
    small { color: #777; font-weight: normal; }
    .status { display: inline-block; border-radius: 1rem; padding: .15rem .6rem; }
    .passed { background: #16803c; color: white; }
    .failed { background: #b42318; color: white; }
    .muted { background: #777; color: white; }
  </style>
</head>
<body>
  <h1>État des providers Generic vStream</h1>
  <div class="date">Dernière exécution : %s</div>
  <p class="note">Un test vérifie la recherche d’un titre de référence, puis tente
  d’obtenir une URL HTTP(S) via le lecteur vStream. Les URL de lecture ne sont
  pas publiées. « Non configuré » signifie que le workflow correspondant
  n’existe pas pour ce provider ; un résultat OK ne garantit pas la disponibilité
  future du flux.</p>
  <div class="table-wrap">
  <table>
    <thead><tr><th>Provider</th><th>Média</th><th>Recherche</th>
      <th>Lecture</th><th>Titre et métadonnées</th><th>Évolution</th></tr></thead>
    <tbody>%s</tbody>
  </table>
  </div>
</body>
</html>
""" % (html.escape(formatted_date), '\n'.join(rows))


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('report', help='path to the JSON report')
    parser.add_argument('--output', required=True, help='path to the HTML file')
    args = parser.parse_args(argv)

    with open(args.report, 'r') as report_file:
        report = json.load(report_file)
    output_dir = os.path.dirname(os.path.abspath(args.output))
    if not os.path.isdir(output_dir):
        os.makedirs(output_dir)
    with open(args.output, 'w') as output_file:
        output_file.write(render(report))
        output_file.write('\n')
    print('Rapport HTML écrit dans %s' % args.output)


if __name__ == '__main__':
    main()
