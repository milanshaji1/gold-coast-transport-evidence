"""Freeze public source responses; rebuilds read these bytes without contacting upstream."""

import hashlib
import json
import time
from datetime import UTC, datetime
from pathlib import Path
from urllib.parse import urlencode
from urllib.request import urlopen

from transport.ingest import collect_pages, validate
from transport.warehouse import build_warehouse

CRASH_API = "https://www.data.qld.gov.au/api/3/action/"
CRASHES = "crash-data-from-queensland-roads"
RESOURCE = "e88943c0-5968-4972-a15f-38e120d72ec0"
BOUNDARY = "https://spatial-gis.information.qld.gov.au/arcgis/rest/services/Boundaries/AdministrativeBoundaries/MapServer/1"


def download(url):
    for attempt in range(3):
        try:
            with urlopen(url, timeout=60) as response:
                return response.read()
        except (OSError, TimeoutError):
            if attempt == 2:
                raise
            time.sleep(2**attempt)


def dump(path, data):
    path.write_text(json.dumps(data, indent=2, sort_keys=True, allow_nan=False) + "\n")


def dataset_url(name):
    return CRASH_API + "package_show?" + urlencode({"id": name})


def recorder(raw, sources):
    """A function that downloads a URL, keeps the exact bytes and adds their hash to sources."""

    def save(name, url):
        content = download(url)
        (raw / name).write_bytes(content)
        sources.append(
            {
                "file": name,
                "url": url,
                "sha256": hashlib.sha256(content).hexdigest(),
                "bytes": len(content),
                "retrieved_utc": datetime.now(UTC).isoformat(),
            }
        )
        return json.loads(content)

    return save


def download_crashes(save, filters):
    """Every matching crash row, read twice, plus the dataset's metadata.

    The datastore has no snapshot token, so this compares two complete sorted passes and
    checks that the publisher's file version stays the same throughout.
    """

    def pages(prefix):
        def page(offset, limit):
            result = save(
                f"{prefix}_{offset:06d}.json",
                CRASH_API
                + "datastore_search?"
                + urlencode(
                    {
                        "resource_id": RESOURCE,
                        "filters": json.dumps(filters),
                        "sort": "_id asc",
                        "offset": offset,
                        "limit": limit,
                    }
                ),
            )
            count = len(result.get("result", {}).get("records", []))
            print(f"Saved {prefix} offset {offset}: {count} rows", flush=True)
            return result

        return page

    metadata = save("crash_metadata.json", dataset_url(CRASHES))
    rows = collect_pages(pages("crashes"))
    after = save("crash_metadata_after.json", dataset_url(CRASHES))
    verify_resource_version(crash_resource(metadata), crash_resource(after))
    verify_page_content(rows, collect_pages(pages("verify")))
    confirmed = save("crash_metadata_confirmed.json", dataset_url(CRASHES))
    verify_resource_version(crash_resource(metadata), crash_resource(confirmed))
    return rows, metadata


def crash_resource(metadata):
    return next(r for r in metadata["result"]["resources"] if r["id"] == RESOURCE)


def snapshot_id(sources):
    return hashlib.sha256("".join(s["sha256"] for s in sources).encode()).hexdigest()[:16]


def snapshot_manifest(rows, metadata, sources):
    return {
        "snapshot_id": snapshot_id(sources),
        "resource_id": RESOURCE,
        "row_count": len(rows),
        "crash_crs": "EPSG:7844",
        "consistency_check": "two matching complete sorted passes and stable resource metadata; not a transactional snapshot",
        "publisher": "Queensland Government",
        "crash_licence": metadata["result"].get("license_title"),
        "sources": sources,
    }


def acquire(root):
    """Save the source's current data in a new raw folder. Nothing else is written."""
    raw = root / "data/raw" / datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    raw.mkdir(parents=True, exist_ok=False)
    sources = []
    save = recorder(raw, sources)
    rows, metadata = download_crashes(save, {"Loc_Local_Government_Area": "Gold Coast City"})
    save("boundary_metadata.json", BOUNDARY + "?f=pjson")
    # Native ArcGIS service is Web Mercator; request explicit GDA2020 output.
    boundary = save(
        "boundary.json",
        BOUNDARY
        + "/query?"
        + urlencode(
            {
                "where": "lga='Gold Coast City'",
                "outFields": "*",
                "returnGeometry": "true",
                "outSR": "7844",
                "f": "json",
            }
        ),
    )
    if boundary.get("exceededTransferLimit") or len(boundary.get("features", [])) != 1:
        raise ValueError("expected exactly one official LGA polygon")
    save("boundary_licence.json", dataset_url("local-government-area-boundaries-queensland"))
    dump(
        raw / "manifest.json",
        snapshot_manifest(rows, metadata, sources) | {"boundary_requested_crs": "EPSG:7844"},
    )
    print(f"Saved {raw}. The published snapshot is unchanged.", flush=True)
    return raw


def verify_resource_version(before, after):
    fields = ("id", "last_modified", "hash", "metadata_modified")
    if not before.get("id") or not any(before.get(k) for k in ("last_modified", "hash")):
        raise ValueError("trustworthy resource version metadata unavailable")
    if any(before.get(k) != after.get(k) for k in fields):
        raise ValueError("publisher resource changed during download")


def verify_page_content(first, second):
    if first != second:
        raise ValueError("source content changed between complete passes")


def read_snapshot(raw):
    manifest = json.loads((raw / "manifest.json").read_text())
    sources = manifest["sources"]
    names = [s["file"] for s in sources]
    if len(set(names)) != len(names) or any(Path(n).name != n for n in names):
        raise ValueError("invalid manifest file names")
    for source in sources:
        if hashlib.sha256((raw / source["file"]).read_bytes()).hexdigest() != source["sha256"]:
            raise ValueError("snapshot hash mismatch")
    if snapshot_id(sources) != manifest["snapshot_id"]:
        raise ValueError("snapshot identity mismatch")
    pages = sorted(n for n in names if n.startswith("crashes_") and n.endswith(".json"))
    if {p.name for p in raw.glob("crashes_*.json")} != set(pages):
        raise ValueError("unmanifested crash page")
    if not pages:
        raise ValueError("no manifested crash pages")
    by_offset = {}
    for name in pages:
        offset = int(Path(name).stem.split("_")[1])
        if offset in by_offset:
            raise ValueError("duplicate page offset")
        by_offset[offset] = json.loads((raw / name).read_text())
    consumed = set()

    def page(offset, limit):
        if offset not in by_offset:
            raise ValueError("missing page offset")
        consumed.add(offset)
        return by_offset[offset]

    rows = collect_pages(page)
    if consumed != set(by_offset):
        raise ValueError("unused manifested page")
    if len(rows) != manifest["row_count"]:
        raise ValueError("manifest row count mismatch")
    return manifest, rows


def rebuild(root, raw):
    """Clean one saved snapshot. Refuses any but the published one, before writing anything."""
    manifest, rows = read_snapshot(raw)
    freeze = root / "evidence/freeze.json"
    if freeze.exists():
        published = json.loads(freeze.read_text())["contract"]["snapshot_id"]
        if manifest["snapshot_id"] != published:
            raise ValueError(
                f"the published results use snapshot {published}, not {manifest['snapshot_id']}"
            )
    good, bad, quality = validate(rows)
    out = root / "data/curated"
    out.mkdir(exist_ok=True)
    good.to_parquet(out / "crashes.parquet", index=False)
    bad.to_parquet(out / "quarantine.parquet", index=False)
    quality["snapshot_id"] = manifest["snapshot_id"]
    quality["warehouse"] = build_warehouse(good, out / "transport.duckdb")
    quality["year_month_counts"] = [
        {"year": int(y), "month": int(m), "crashes": int(n)}
        for (y, m), n in good.groupby(["year", "month"]).size().items()
    ]
    dump(root / "evidence/quality.json", quality)
    dump(root / "evidence/source-manifest.json", manifest)
    (root / "evidence/snapshot-path.txt").write_text(str(raw.relative_to(root)) + "\n")
    print({k: v for k, v in quality.items() if k != "year_month_counts"}, flush=True)


if __name__ == "__main__":
    import sys

    root = Path(__file__).resolve().parents[2]
    if len(sys.argv) > 1:
        rebuild(root, root / sys.argv[1])
    else:
        acquire(root)
