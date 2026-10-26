"""Validate a private map package; import only with --apply and DATABASE_URL.

Run using a database administrator after migration 003. Existing packages are
immutable: changed content for an existing finding fails rather than overwriting
review decisions. Previews must also be installed at AERIAL_PACKAGE_ROOT.
"""
import argparse
import hashlib
import json
import os
from pathlib import Path


def validate(package):
    catalog = json.loads((package / 'catalog.json').read_text())
    provenance = json.loads((package / 'provenance.json').read_text())
    private = {r['id']: r for r in provenance['findings']}
    public = {r['id']: r for r in catalog['findings']}
    if len(private) != len(provenance['findings']) or len(public) != len(catalog['findings']) or set(private) != set(public):
        raise ValueError('Duplicate or mismatched finding identities')
    for identity, row in public.items():
        if row['position'] != private[identity]['position']:
            raise ValueError('Catalog/provenance location mismatch')
        for entry in private[identity]['previews']:
            path = (package / entry['file']).resolve()
            if not path.is_relative_to(package) or not path.is_file():
                raise ValueError('Invalid preview path')
            if hashlib.sha256(path.read_bytes()).hexdigest() != entry['sha256']:
                raise ValueError('Preview checksum mismatch')
    return public, private


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('package',type=Path)
    parser.add_argument('--apply',action='store_true')
    args = parser.parse_args()
    public, private = validate(args.package.resolve())
    if not args.apply:
        print(f'Validated {len(public)} findings and all preview hashes. Dry run; database unchanged.')
        return
    import psycopg
    from psycopg.types.json import Jsonb
    with psycopg.connect(os.environ['DATABASE_URL']) as conn:
        conn.execute('SELECT pg_advisory_xact_lock(7310421)')
        for identity, row in public.items():
            checksum = hashlib.sha256(json.dumps([row,private[identity]],sort_keys=True).encode()).hexdigest()
            previous = conn.execute('SELECT package_sha256 FROM aerial_findings WHERE id=%s',(identity,)).fetchone()
            if previous:
                if previous[0] != checksum:
                    raise ValueError(f'Changed existing finding {identity}; explicit version migration required')
                continue
            conn.execute('INSERT INTO aerial_findings(id,catalog,provenance,package_sha256) VALUES (%s,%s,%s,%s)',
                         (identity,Jsonb(row),Jsonb(private[identity]),checksum))
    print(f'Imported/reused {len(public)} findings. No sites or workflow decisions created.')


if __name__ == '__main__':
    main()
