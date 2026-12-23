#!/usr/bin/env python3
"""Build the static Kodi repository published on GitHub Pages."""

import argparse
import hashlib
import json
import os
import shutil
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
ADDON_ID = "plugin.video.vstream"
REPOSITORY_ID = "repository.vstream"
JEXFLOW_ID = "script.module.jexflow"
JEXFLOW_REPOSITORY = "detobel36/script.module.jexflow"
ADDONS_TO_PUBLISH = (ADDON_ID, REPOSITORY_ID, JEXFLOW_ID)


def parse_addon_xml(data, expected_id):
    root = ET.fromstring(data)
    if root.tag != "addon" or root.get("id") != expected_id:
        raise ValueError("Expected addon.xml for %s" % expected_id)
    return root


def addon_manifest_with_version(data, addon_id, version):
    root = parse_addon_xml(data, addon_id)
    root.set("version", version)
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def dependency_version(addon_xml, dependency_id):
    root = parse_addon_xml(addon_xml.read_bytes(), ADDON_ID)
    for dependency in root.findall("./requires/import"):
        if dependency.get("addon") == dependency_id:
            version = dependency.get("version")
            if version:
                return version
            raise ValueError("Dependency %s must have a pinned version" % dependency_id)
    raise ValueError("Missing dependency %s in %s" % (dependency_id, addon_xml))


def request_bytes(url, *, github_api=False):
    headers = {"User-Agent": "detobel36-kodi-repository-builder"}
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    if github_api:
        headers["Accept"] = "application/vnd.github+json"
        headers["X-GitHub-Api-Version"] = "2022-11-28"
        if token:
            headers["Authorization"] = "Bearer " + token
    request = urllib.request.Request(url, headers=headers)
    with urllib.request.urlopen(request, timeout=60) as response:
        return response.read()


def fetch_jexflow_zip(required_version):
    page = 1
    asset_name = "%s-%s.zip" % (JEXFLOW_ID, required_version)
    while True:
        releases_url = (
            "https://api.github.com/repos/%s/releases?per_page=100&page=%d"
            % (JEXFLOW_REPOSITORY, page)
        )
        releases = json.loads(request_bytes(releases_url, github_api=True).decode("utf-8"))
        for release in releases:
            for asset in release.get("assets", []):
                if asset.get("name") == asset_name:
                    archive = request_bytes(asset["browser_download_url"])
                    with zipfile.ZipFile(_bytes_io(archive)) as bundle:
                        manifest_name = JEXFLOW_ID + "/addon.xml"
                        if manifest_name not in bundle.namelist():
                            raise ValueError(
                                "%s does not contain %s"
                                % (asset_name, manifest_name)
                            )
                        manifest = bundle.read(manifest_name)
                    addon = parse_addon_xml(manifest, JEXFLOW_ID)
                    actual_version = addon.get("version")
                    if actual_version != required_version:
                        raise ValueError(
                            "%s contains Jexflow %s, but vStream requires %s"
                            % (asset_name, actual_version, required_version)
                        )
                    return archive, manifest
        if len(releases) < 100:
            break
        page += 1
    raise ValueError(
        "No release asset %s found in %s"
        % (asset_name, JEXFLOW_REPOSITORY)
    )


def _bytes_io(data):
    from io import BytesIO

    return BytesIO(data)


def zip_addon(source_dir, output_zip, addon_id, manifest_data=None):
    with zipfile.ZipFile(output_zip, "w", zipfile.ZIP_DEFLATED) as archive:
        for path in sorted(source_dir.rglob("*")):
            if not path.is_file():
                continue
            if "__pycache__" in path.parts:
                continue
            archive_path = str(Path(addon_id) / path.relative_to(source_dir))
            if path == source_dir / "addon.xml" and manifest_data is not None:
                archive.writestr(archive_path, manifest_data)
            else:
                archive.write(path, archive_path)


def write_repository(output_dir, release_dir, addon_version):
    addon_sources = {
        ADDON_ID: ROOT / ADDON_ID,
        REPOSITORY_ID: ROOT / REPOSITORY_ID,
    }

    for addon_id in ADDONS_TO_PUBLISH:
        addon_dir = output_dir / addon_id
        addon_dir.mkdir(parents=True, exist_ok=True)
        if addon_id in addon_sources:
            source = addon_sources[addon_id]
            manifest = source / "addon.xml"
            source_manifest = manifest.read_bytes()
            addon_manifest = (
                addon_manifest_with_version(source_manifest, addon_id, addon_version)
                if addon_id == ADDON_ID
                else source_manifest
            )
            (addon_dir / "addon.xml").write_bytes(addon_manifest)
            addon = parse_addon_xml(addon_manifest, addon_id)
            version = addon.get("version")
            archive_name = "%s-%s.zip" % (addon_id, version)
            archive_path = addon_dir / archive_name
            zip_addon(
                source,
                archive_path,
                addon_id,
                manifest_data=addon_manifest if addon_id == ADDON_ID else None,
            )
        else:
            version = dependency_version(ROOT / ADDON_ID / "addon.xml", JEXFLOW_ID)
            archive_name = "%s-%s.zip" % (addon_id, version)
            archive_path = addon_dir / archive_name
            archive_bytes, manifest = fetch_jexflow_zip(version)
            archive_path.write_bytes(archive_bytes)
            (addon_dir / "addon.xml").write_bytes(manifest)

        release_dir.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(archive_path, release_dir / archive_name)

    repository_version = parse_addon_xml(
        (output_dir / REPOSITORY_ID / "addon.xml").read_bytes(), REPOSITORY_ID
    ).get("version")
    plugin_version = parse_addon_xml(
        (output_dir / ADDON_ID / "addon.xml").read_bytes(), ADDON_ID
    ).get("version")
    jexflow_version = parse_addon_xml(
        (output_dir / JEXFLOW_ID / "addon.xml").read_bytes(), JEXFLOW_ID
    ).get("version")

    manifests = [
        ET.fromstring((output_dir / addon_id / "addon.xml").read_bytes())
        for addon_id in ADDONS_TO_PUBLISH
    ]
    root = ET.Element("addons")
    for addon in manifests:
        root.append(addon)
    ET.indent(root, space="  ")
    addons_xml = (
        b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
        + ET.tostring(root, encoding="utf-8")
        + b"\n"
    )
    (output_dir / "addons.xml").write_bytes(addons_xml)
    (output_dir / "addons.xml.md5").write_text(
        hashlib.md5(addons_xml).hexdigest(), encoding="ascii"
    )
    (output_dir / ".nojekyll").touch()
    (output_dir / "index.html").write_text(
        """<!doctype html>
<html lang="fr">
<head><meta charset="utf-8"><title>Dépôt Kodi vStream</title></head>
<body>
  <h1>Dépôt Kodi vStream</h1>
  <p>Téléchargez et installez le dépôt Kodi pour obtenir vStream et ses dépendances.</p>
  <p><a href="repository.vstream/repository.vstream-%s.zip">Télécharger le dépôt Kodi vStream</a></p>
  <ul>
    <li><a href="%s/%s-%s.zip">vStream %s</a></li>
    <li><a href="%s/%s-%s.zip">script.module.jexflow %s</a></li>
  </ul>
  <p>Dans Kodi, installez d’abord le ZIP du dépôt avec
     <strong>Extensions → Installer depuis un fichier zip</strong>, puis installez vStream
     depuis ce dépôt.</p>
</body>
</html>
""" % (
            repository_version,
            ADDON_ID,
            ADDON_ID,
            plugin_version,
            plugin_version,
            JEXFLOW_ID,
            JEXFLOW_ID,
            jexflow_version,
            jexflow_version,
        ),
        encoding="utf-8",
    )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--version", required=True, help="Version assigned to vStream")
    parser.add_argument("--output", type=Path, required=True, help="Kodi repo output directory")
    parser.add_argument(
        "--release-output", type=Path, required=True, help="Directory for release ZIPs"
    )
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    args.release_output.mkdir(parents=True, exist_ok=True)
    write_repository(args.output, args.release_output, args.version)
    print("Kodi repository built at %s" % args.output)


if __name__ == "__main__":
    main()
