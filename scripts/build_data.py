#!/usr/bin/env python3
"""
Build bats JSON from Wikidata + Wikimedia Commons.

Queries Wikidata for Chiroptera species found in a given country,
using P225 (taxon name) for proper Latin binomial names and
traversing taxonomy for family classification.

Usage:
    python3 scripts/build_data.py               # builds both regions
    python3 scripts/build_data.py --region brazil
    python3 scripts/build_data.py --region uk

Output:
    data/bats_brazil.json / data/bats_uk.json
"""

import argparse
import json
import re
import time
import urllib.parse
import urllib.request
import os
import sys

SCRIPT_DIR = os.path.dirname(os.path.abspath(__file__))
PROJECT_DIR = os.path.dirname(SCRIPT_DIR)

WIKIDATA_SPARQL_URL = "https://query.wikidata.org/sparql"
COMMONS_API_URL = "https://commons.wikimedia.org/w/api.php"

# Region configs: Wikidata country entity, label, range clauses
REGIONS = {
    "brazil": {
        "label": "Brazilian",
        "country_id": "Q155",
        "output": os.path.join(PROJECT_DIR, "data", "bats_brazil.json"),
        "range_clauses": """
  {
    ?species wdt:P183 wd:Q155 .
  } UNION {
    ?species wdt:P2974 wd:Q155 .
  } UNION {
    ?species wdt:P9714 wd:Q155 .
  } UNION {
    ?species wdt:P9714 ?range .
    ?range wdt:P17 wd:Q155 .
  }""",
        "range_clauses_simple": """
  { ?species wdt:P183 wd:Q155 . }
  UNION
  { ?species wdt:P2974 wd:Q155 . }
  UNION
  { ?species wdt:P9714 wd:Q155 . }""",
    },
    "uk": {
        "label": "British",
        "country_id": "Q145",
        "output": os.path.join(PROJECT_DIR, "data", "bats_uk.json"),
        # UK has only ~17 species; Wikidata range properties are incomplete,
        # so we use a VALUES list of known UK bat taxon names instead.
        "known_species": True,
    },
}

# All 17 resident UK bat species
UK_BAT_SPECIES = [
    "Barbastella barbastellus",
    "Eptesicus serotinus",
    "Myotis alcathoe",
    "Myotis bechsteinii",
    "Myotis brandtii",
    "Myotis daubentonii",
    "Myotis mystacinus",
    "Myotis nattereri",
    "Nyctalus leisleri",
    "Nyctalus noctula",
    "Pipistrellus nathusii",
    "Pipistrellus pipistrellus",
    "Pipistrellus pygmaeus",
    "Plecotus auritus",
    "Plecotus austriacus",
    "Rhinolophus ferrumequinum",
    "Rhinolophus hipposideros",
]

UK_SPARQL_QUERY = """
SELECT DISTINCT ?species ?taxonName ?commonNameEN ?familyTaxonName ?image WHERE {
  VALUES ?taxonName { """ + " ".join(f'"{s}"' for s in UK_BAT_SPECIES) + """ }

  ?species wdt:P31 wd:Q16521 ;
           wdt:P105 wd:Q7432 ;
           wdt:P225 ?taxonName .

  OPTIONAL {
    ?species wdt:P171+ ?family .
    ?family wdt:P105 wd:Q35409 ;
            wdt:P225 ?familyTaxonName .
  }

  OPTIONAL { ?species wdt:P18 ?image . }

  OPTIONAL {
    ?species wdt:P1843 ?commonNameEN .
    FILTER(LANG(?commonNameEN) = "en")
  }
}
ORDER BY ?taxonName
"""


def make_sparql_query(range_clauses, include_common_name=True):
    common_name_block = """
  # English common name
  OPTIONAL {
    ?species wdt:P1843 ?commonNameEN .
    FILTER(LANG(?commonNameEN) = "en")
  }""" if include_common_name else ""

    select_extra = " ?commonNameEN" if include_common_name else ""

    return f"""
SELECT DISTINCT ?species ?taxonName{select_extra} ?familyTaxonName ?image WHERE {{
  ?species wdt:P31 wd:Q16521 ;
           wdt:P105 wd:Q7432 ;
           wdt:P225 ?taxonName ;
           wdt:P171+ wd:Q28425 .
{range_clauses}

  # Get family via parent taxon chain
  OPTIONAL {{
    ?species wdt:P171+ ?family .
    ?family wdt:P105 wd:Q35409 ;
            wdt:P225 ?familyTaxonName .
  }}

  # Image from Wikimedia Commons
  OPTIONAL {{ ?species wdt:P18 ?image . }}
{common_name_block}
}}
ORDER BY ?taxonName
"""


def sparql_query(query):
    """Execute a SPARQL query against Wikidata."""
    params = urllib.parse.urlencode({
        "query": query,
        "format": "json"
    })
    url = f"{WIKIDATA_SPARQL_URL}?{params}"
    req = urllib.request.Request(url, headers={
        "User-Agent": "BatQuizBot/1.0 (bat.solhann.net; educational project)",
        "Accept": "application/sparql-results+json"
    })
    with urllib.request.urlopen(req, timeout=120) as resp:
        return json.loads(resp.read().decode("utf-8"))


def get_commons_thumb(filename, width=400):
    """Get a thumbnail URL for a Wikimedia Commons file."""
    params = urllib.parse.urlencode({
        "action": "query",
        "titles": f"File:{filename}",
        "prop": "imageinfo",
        "iiprop": "url|extmetadata",
        "iiurlwidth": width,
        "format": "json"
    })
    url = f"{COMMONS_API_URL}?{params}"
    req = urllib.request.Request(url, headers={
        "User-Agent": "BatQuizBot/1.0 (bat.solhann.net; educational project)"
    })
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        pages = data.get("query", {}).get("pages", {})
        for page in pages.values():
            ii = page.get("imageinfo", [{}])[0]
            thumb_url = ii.get("thumburl", "")
            ext = ii.get("extmetadata", {})
            artist = ext.get("Artist", {}).get("value", "Unknown")
            license_name = ext.get("LicenseShortName", {}).get("value", "")
            artist = re.sub(r"<[^>]+>", "", artist).strip()
            attribution = f"{artist}, {license_name}, via Wikimedia Commons"
            return thumb_url, attribution
    except Exception as e:
        print(f"  Warning: Could not fetch Commons info: {e}")
    return "", ""


def filename_from_commons_url(url):
    """Extract filename from a Wikimedia Commons URL."""
    if not url:
        return ""
    parts = url.split("/")
    filename = parts[-1]
    return urllib.parse.unquote(filename)


def get_common_name_from_wikipedia(latin_name):
    """Try to get the English common name from Wikipedia page title."""
    try:
        params = urllib.parse.urlencode({
            "action": "query",
            "titles": latin_name,
            "prop": "pageprops",
            "format": "json",
            "redirects": 1
        })
        url = f"https://en.wikipedia.org/w/api.php?{params}"
        req = urllib.request.Request(url, headers={
            "User-Agent": "BatQuizBot/1.0 (bat.solhann.net; educational project)"
        })
        with urllib.request.urlopen(req, timeout=15) as resp:
            data = json.loads(resp.read().decode("utf-8"))

        # Check redirects - if Latin name redirects to a common name article
        redirects = data.get("query", {}).get("redirects", [])
        if redirects:
            target = redirects[-1].get("to", "")
            if target and target != latin_name:
                return target

        pages = data.get("query", {}).get("pages", {})
        for page_id, page in pages.items():
            if page_id == "-1":
                return ""
            title = page.get("title", "")
            if title and title != latin_name:
                return title
    except Exception:
        pass
    return ""


def build_region(region_key):
    """Build bat data for a single region."""
    cfg = REGIONS[region_key]
    output_path = cfg["output"]

    print(f"Querying Wikidata for {cfg['label']} bat species...")
    print("  Using P225 (taxon name) for proper Latin binomial names")

    if cfg.get("known_species"):
        # Use known species list (e.g. UK)
        result = sparql_query(UK_SPARQL_QUERY)
        bindings = result.get("results", {}).get("bindings", [])
        print(f"  Known-species query returned {len(bindings)} results")
    else:
        # Try full query first
        full_query = make_sparql_query(cfg["range_clauses"], include_common_name=True)
        simple_query = make_sparql_query(cfg["range_clauses_simple"], include_common_name=False)

        try:
            result = sparql_query(full_query)
            bindings = result.get("results", {}).get("bindings", [])
            print(f"  Full query returned {len(bindings)} results")
        except Exception as e:
            print(f"  Full query failed ({e}), trying simpler query...")
            result = sparql_query(simple_query)
            bindings = result.get("results", {}).get("bindings", [])
            print(f"  Simple query returned {len(bindings)} results")

    if not bindings:
        print("No results from Wikidata. Check query or try again later.")
        sys.exit(1)

    # Deduplicate by species URI, keeping best data
    species_map = {}
    for b in bindings:
        uri = b.get("species", {}).get("value", "")
        taxon_name = b.get("taxonName", {}).get("value", "")
        common_name = b.get("commonNameEN", {}).get("value", "")
        family = b.get("familyTaxonName", {}).get("value", "")
        image_url = b.get("image", {}).get("value", "")

        if not taxon_name:
            continue

        # Skip subspecies (three-part names)
        if len(taxon_name.split()) > 2:
            continue

        if uri not in species_map:
            species_map[uri] = {
                "latinName": taxon_name,
                "commonName": common_name,
                "family": family,
                "imageCommonsUrl": image_url,
            }
        else:
            existing = species_map[uri]
            if not existing["commonName"] and common_name:
                existing["commonName"] = common_name
            if not existing["family"] and family:
                existing["family"] = family
            if not existing["imageCommonsUrl"] and image_url:
                existing["imageCommonsUrl"] = image_url

    species_list = sorted(species_map.values(), key=lambda x: x["latinName"])
    print(f"\nFound {len(species_list)} unique species")

    # Fetch thumbnail URLs and attribution from Commons
    bats = []
    with_image = 0
    without_image = 0

    for i, sp in enumerate(species_list):
        entry = {
            "id": i + 1,
            "latinName": sp["latinName"],
            "commonName": sp["commonName"],
            "family": sp["family"],
            "imageUrl": "",
            "imageAttribution": ""
        }

        if sp["imageCommonsUrl"]:
            filename = filename_from_commons_url(sp["imageCommonsUrl"])
            if filename:
                print(f"  [{i+1}/{len(species_list)}] {sp['latinName']} - fetching image...")
                thumb_url, attribution = get_commons_thumb(filename)
                if thumb_url:
                    entry["imageUrl"] = thumb_url
                    entry["imageAttribution"] = attribution
                    with_image += 1
                else:
                    without_image += 1
                time.sleep(0.15)
            else:
                without_image += 1
        else:
            without_image += 1
            print(f"  [{i+1}/{len(species_list)}] {sp['latinName']} - no image on Wikidata")

        bats.append(entry)

    # Fill in missing common names from Wikipedia
    print("\nFetching missing common names from Wikipedia...")
    missing_names = [b for b in bats if not b["commonName"]]
    for i, bat in enumerate(missing_names):
        print(f"  [{i+1}/{len(missing_names)}] {bat['latinName']}...")
        bat["commonName"] = get_common_name_from_wikipedia(bat["latinName"])
        time.sleep(0.1)

    # Write output
    os.makedirs(os.path.dirname(output_path), exist_ok=True)
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(bats, f, indent=2, ensure_ascii=False)

    # Summary
    with_common = sum(1 for b in bats if b["commonName"])
    with_family = sum(1 for b in bats if b["family"])

    print(f"\nDone! Wrote {len(bats)} species to {output_path}")
    print(f"  With images:       {with_image}")
    print(f"  Without images:    {without_image}")
    print(f"  With common name:  {with_common}")
    print(f"  With family:       {with_family}")

    missing = [b["latinName"] for b in bats if not b["imageUrl"]]
    if missing:
        print(f"\nSpecies without images ({len(missing)}):")
        for name in missing:
            print(f"  - {name}")


def main():
    parser = argparse.ArgumentParser(description="Build bat quiz data from Wikidata")
    parser.add_argument("--region", choices=list(REGIONS.keys()),
                        help="Region to build (default: all)")
    args = parser.parse_args()

    regions = [args.region] if args.region else list(REGIONS.keys())
    for region in regions:
        build_region(region)
        print()


if __name__ == "__main__":
    main()
