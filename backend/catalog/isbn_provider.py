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


def lookup_isbn(isbn):
    return ISBN_METADATA.get(isbn)
