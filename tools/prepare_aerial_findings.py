"""Build a new, traceable point inventory; never modify annotation releases.

Requires rasterio and Pillow. Output must be a new directory. Only catalog.json
is suitable for browser publication; provenance and previews remain private.
"""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path

CLASSES = {
    'visible_water': 'Visible water',
    'open_construction_pit_or_basin': 'Construction pit or basin',
    'storage_tank': 'Storage tank',
    'open_container': 'Open container',
    'debris_accumulation': 'Debris accumulation',
}


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def build(workspace, output):
    import rasterio
    from rasterio.warp import transform
    from PIL import Image

    ortho_path = workspace / 'datasets/releases/annotation_expansion_v1_1/annotations.json'
    raw_path = workspace / 'reviews/raw_adjudication_v3/adjudications.json'
    ortho = json.loads(ortho_path.read_text())
    raw = json.loads(raw_path.read_text())
    overrides = {r['record_id']: r for r in raw['orthophoto_identity_overrides']}
    tiles = {t['id']: t for t in ortho['tiles']}
    groups = {}

    def group(identity, cls):
        key = f'{cls}:{identity}'
        if key not in groups:
            groups[key] = {'id': 'AF-' + hashlib.sha256(key.encode()).hexdigest()[:16],
                           'physical_identity': identity, 'class_name': cls,
                           'orthophoto_records': [], 'raw_records': []}
        return groups[key]

    for original in ortho['annotations']:
        override = overrides.get(original['id'])
        if not override and not (original['disposition'] == 'target' and original['review_status'] == 'accepted'):
            continue
        cls = override['effective_class'] if override else original['class_name']
        identity = override['effective_physical_feature_id'] if override else original['physical_feature_id']
        group(identity, cls)['orthophoto_records'].append({'record': original, 'override': override})
    for record in raw['records']:
        if record['disposition'] == 'target_identity':
            group(record['provisional_physical_feature_id'], record['effective_class'])['raw_records'].append(record)

    output.mkdir(parents=True, exist_ok=False)
    (output / 'previews').mkdir()
    catalog = []
    rasters = {}
    try:
        for key, item in sorted(groups.items()):
            choices = []
            restrictions = set()
            areas = set()
            for entry in item['orthophoto_records']:
                record = entry['record']
                tile = tiles[record['tile_id']]
                areas.add(tile['area'].replace('_', ' '))
                holds = record.get('default_training_exclusion_reasons', [])
                restrictions.update(holds)
                # A point location is independent of training/boundary approval.
                # Conservatively require a view without existing quality exclusions.
                if not holds:
                    choices.append((record, tile))
            for record in item['raw_records']:
                areas.add(record['area'].replace('_', ' '))
                restrictions.update(record.get('preserved_quality_exclusion_reasons', []))
            position = None
            item['location_provenance'] = None
            if choices:
                record, tile = sorted(choices, key=lambda pair: pair[0]['id'])[0]
                source = workspace / tile['source']
                if source not in rasters:
                    rasters[source] = rasterio.open(source)
                dataset = rasters[source]
                if dataset.crs.to_epsg() != 32643:
                    raise ValueError(f'Unexpected CRS: {source}')
                if any(abs(a-b) > 1e-7 for a,b in zip(list(dataset.transform)[:6], tile['source_affine'])):
                    raise ValueError(f'Affine mismatch: {tile["id"]}')
                ring = record['source_pixel_geometry']['rings'][0]
                px = (min(p[0] for p in ring) + max(p[0] for p in ring)) / 2
                py = (min(p[1] for p in ring) + max(p[1] for p in ring)) / 2
                if not (0 <= px < dataset.width and 0 <= py < dataset.height):
                    raise ValueError('Point outside raster')
                east, north = dataset.transform * (px, py)
                lng, lat = transform(dataset.crs, 'EPSG:4326', [east], [north])
                position = {'lat': lat[0], 'lng': lng[0]}
                item['location_provenance'] = {'annotation_id': record['id'], 'tile_id': tile['id'],
                    'source': tile['source'], 'source_pixel': [px, py],
                    'method': 'annotation_envelope_midpoint_via_verified_raster_affine',
                    'source_crs': 'EPSG:32643', 'positional_accuracy_metres': None}
            previews = []
            for entry in item['orthophoto_records']:
                record = entry['record']; tile = tiles[record['tile_id']]
                source = (ortho_path.parent / tile['image']).resolve()
                if not source.is_relative_to(workspace):
                    raise ValueError('Image outside workspace')
                name = f'{item["id"]}-{record["id"]}.jpg'
                with Image.open(source) as image:
                    image = image.convert('RGB')
                    image.thumbnail((1000, 1000))
                    image.save(output / 'previews' / name, quality=90)
                previews.append({'file': 'previews/' + name, 'source': str(source.relative_to(workspace)),
                                 'source_sha256': digest(source), 'sha256': digest(output / 'previews' / name)})
            for record in item['raw_records']:
                source = workspace / Path(record['source_candidate_file']).parent / record['detail_image']
                if not source.is_file():
                    raise ValueError(f'Missing raw detail: {source}')
                name = f'{item["id"]}-{record["candidate_id"]}.jpg'
                with Image.open(source) as image:
                    image = image.convert('RGB'); image.thumbnail((1000, 1000))
                    image.save(output / 'previews' / name, quality=90)
                previews.append({'file': 'previews/' + name, 'source': str(source.relative_to(workspace)),
                                 'source_sha256': digest(source), 'sha256': digest(output / 'previews' / name)})
            item['previews'] = previews
            item['restrictions'] = sorted(restrictions)
            item['position'] = position
            catalog.append({'id': item['id'], 'className': item['class_name'],
                'label': CLASSES[item['class_name']], 'areas': sorted(areas),
                'captureDate': '2026-08-19', 'position': position,
                'locationStatus': 'mapped' if position else 'awaiting_location_review',
                'fieldStatus': 'Not inspected', 'evidenceCount': len(previews),
                'hasRestrictions': bool(restrictions)})
    finally:
        for dataset in rasters.values():
            dataset.close()
    result = {'version': 1, 'captureDate': '2026-08-19', 'findings': catalog}
    (output / 'catalog.json').write_text(json.dumps(result, indent=2) + '\n')
    private = {'version': 1, 'inputs': {str(p.relative_to(workspace)): digest(p) for p in [ortho_path, raw_path]},
               'findings': list(groups.values()), 'training_authorized': False}
    (output / 'provenance.json').write_text(json.dumps(private, indent=2) + '\n')
    counts = Counter(r['locationStatus'] for r in catalog)
    lines = ['# Feature-to-map inventory', '', 'Prepared 26 October 2026. Point locations only; no footprint or positional-accuracy acceptance implied.', '',
             f'Total class-specific identity groups: {len(catalog)}. Status counts: {dict(counts)}.', '',
             '| ID | Class | Area | Location | Evidence views |', '| --- | --- | --- | --- | --- |']
    lines.extend(f'| {r["id"]} | {r["label"]} | {", ".join(r["areas"])} | {r["locationStatus"]} | {r["evidenceCount"]} |' for r in catalog)
    (output / 'Inventory.md').write_text('\n'.join(lines) + '\n')
    print(json.dumps({'output': str(output), 'findings': len(catalog), 'counts': counts}))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--workspace', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    build(args.workspace.resolve(), args.output.resolve())
