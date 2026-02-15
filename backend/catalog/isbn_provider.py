import json
import re
import urllib.request


ISBN_METADATA = {
    "9780143127550": {
        "title": "The Martian",
        "author": "Andy Weir",
        "publisher": "Crown",
        "year": 2014,
        "format": "Hardcover",
        "summary": "A stranded astronaut fights to survive on Mars.",
    },
    "9780062316110": {
        "title": "The Alchemist",
        "author": "Paulo Coelho",
        "publisher": "HarperOne",
        "year": 2014,
        "format": "Paperback",
        "summary": "A shepherd journeys in search of a personal legend.",
    },
}


def _parse_year(value):
    if not value:
        return None
    match = re.search(r"\d{4}", str(value))
    if not match:
        return None
    try:
        return int(match.group(0))
    except ValueError:
        return None


def _lookup_open_library(isbn):
    url = f"https://openlibrary.org/api/books?bibkeys=ISBN:{isbn}&format=json&jscmd=data"
    with urllib.request.urlopen(url, timeout=5) as response:
        payload = json.load(response)
    record = payload.get(f"ISBN:{isbn}")
    if not record:
        return None
    authors = ", ".join(
        [author.get("name") for author in record.get("authors", []) if author.get("name")]
    )
    publishers = ", ".join(
        [pub.get("name") for pub in record.get("publishers", []) if pub.get("name")]
    )
    return {
        "title": record.get("title", ""),
        "author": authors,
        "publisher": publishers,
        "year": _parse_year(record.get("publish_date")),
        "format": record.get("physical_format") or "",
        "summary": record.get("notes") or "",
    }


def lookup_isbn(isbn):
    cached = ISBN_METADATA.get(isbn)
    if cached:
        return cached
    try:
        return _lookup_open_library(isbn)
    except Exception:
        return None
