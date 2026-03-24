from datetime import date

from django.core.management.base import BaseCommand
from django.db import transaction

from catalog.models import Book, BookCopy, Branch, LoanRule, Shelf, Subject


def d(value):
    return date.fromisoformat(value)


SHOWCASE_BOOKS = [
    {"title": "Pride and Prejudice", "author": "Jane Austen", "isbn": "9780141439518", "publisher": "Planet eBook", "year": 1813, "publication_date": d("1813-01-28"), "format": "E-Book", "genre": "Classic Fiction", "summary": "A social satire on class, reputation, and judgment.", "author_description": "Jane Austen wrote enduring novels of character and social critique.", "subjects": ["Literature", "Romance", "Classic Fiction"], "ebook_pdf_url": "https://www.planetebook.com/free-ebooks/pride-and-prejudice.pdf"},
    {"title": "Frankenstein", "author": "Mary Shelley", "isbn": "9780143131847", "publisher": "Planet eBook", "year": 1818, "publication_date": d("1818-01-01"), "format": "E-Book", "genre": "Gothic Fiction", "summary": "A scientist confronts the ethics of creation and responsibility.", "author_description": "Mary Shelley pioneered modern science fiction themes.", "subjects": ["Literature", "Ethics", "Science Fiction"], "ebook_pdf_url": "https://www.planetebook.com/free-ebooks/frankenstein.pdf"},
    {"title": "The Great Gatsby", "author": "F. Scott Fitzgerald", "isbn": "9780743273565", "publisher": "Planet eBook", "year": 1925, "publication_date": d("1925-04-10"), "format": "E-Book", "genre": "Classic Fiction", "summary": "A portrait of wealth and disillusionment in the Jazz Age.", "author_description": "Fitzgerald captured the promises and fractures of modern America.", "subjects": ["Literature", "Classic Fiction"], "ebook_pdf_url": "https://www.planetebook.com/free-ebooks/the-great-gatsby.pdf"},
    {"title": "Moby Dick", "author": "Herman Melville", "isbn": "9780142437247", "publisher": "Planet eBook", "year": 1851, "publication_date": d("1851-10-18"), "format": "E-Book", "genre": "Adventure Fiction", "summary": "Ahab's whale hunt becomes a meditation on obsession and fate.", "author_description": "Melville blended maritime adventure with philosophy.", "subjects": ["Literature", "Adventure", "Philosophy"], "ebook_pdf_url": "https://www.planetebook.com/free-ebooks/moby-dick.pdf"},
    {"title": "Dracula", "author": "Bram Stoker", "isbn": "9780141439846", "publisher": "Planet eBook", "year": 1897, "publication_date": d("1897-05-26"), "format": "E-Book", "genre": "Horror", "summary": "A gothic vampire tale about fear, science, and superstition.", "author_description": "Bram Stoker is known for classic gothic horror.", "subjects": ["Literature", "Horror"], "ebook_pdf_url": "https://www.planetebook.com/free-ebooks/dracula.pdf"},
    {"title": "War and Peace", "author": "Leo Tolstoy", "isbn": "9781400079988", "publisher": "Planet eBook", "year": 1869, "publication_date": d("1869-01-01"), "format": "E-Book", "genre": "Historical Fiction", "summary": "An epic of Russian society during the Napoleonic wars.", "author_description": "Tolstoy wrote large-scale realist fiction with ethical depth.", "subjects": ["Literature", "History", "Philosophy"], "ebook_pdf_url": "https://www.planetebook.com/free-ebooks/war-and-peace.pdf"},
    {"title": "A Tale of Two Cities", "author": "Charles Dickens", "isbn": "9780141439600", "publisher": "Planet eBook", "year": 1859, "publication_date": d("1859-04-30"), "format": "E-Book", "genre": "Historical Fiction", "summary": "A story of sacrifice set across London and Paris.", "author_description": "Dickens blended social critique with memorable narratives.", "subjects": ["Literature", "History"], "ebook_pdf_url": "https://www.planetebook.com/free-ebooks/a-tale-of-two-cities.pdf"},
    {"title": "Anna Karenina", "author": "Leo Tolstoy", "isbn": "9780143035008", "publisher": "Planet eBook", "year": 1878, "publication_date": d("1878-01-01"), "format": "E-Book", "genre": "Classic Fiction", "summary": "A tragic study of love, duty, and social pressure.", "author_description": "Tolstoy's fiction examines moral and social conflict.", "subjects": ["Literature", "Psychology"], "ebook_pdf_url": "https://www.planetebook.com/free-ebooks/anna-karenina.pdf"},
    {"title": "The Picture of Dorian Gray", "author": "Oscar Wilde", "isbn": "9780141439570", "publisher": "Planet eBook", "year": 1890, "publication_date": d("1890-06-20"), "format": "E-Book", "genre": "Philosophical Fiction", "summary": "A portrait that ages while its owner pursues indulgence.", "author_description": "Oscar Wilde wrote wit-rich works on aesthetics and society.", "subjects": ["Literature", "Ethics"], "ebook_pdf_url": "https://www.planetebook.com/free-ebooks/the-picture-of-dorian-gray.pdf"},
    {"title": "Great Expectations", "author": "Charles Dickens", "isbn": "9780141439563", "publisher": "Planet eBook", "year": 1861, "publication_date": d("1861-08-01"), "format": "E-Book", "genre": "Classic Fiction", "summary": "Pip's rise and self-discovery in Victorian England.", "author_description": "Dickens explored inequality through character-driven fiction.", "subjects": ["Literature", "Coming of Age"], "ebook_pdf_url": "https://www.planetebook.com/free-ebooks/great-expectations.pdf"},
    {"title": "Jane Eyre", "author": "Charlotte Bronte", "isbn": "9780141441146", "publisher": "Planet eBook", "year": 1847, "publication_date": d("1847-10-16"), "format": "E-Book", "genre": "Classic Fiction", "summary": "A governess seeks dignity, independence, and love.", "author_description": "Charlotte Bronte wrote psychologically rich Victorian novels.", "subjects": ["Literature", "Feminist Studies"], "ebook_pdf_url": "https://www.planetebook.com/free-ebooks/jane-eyre.pdf"},
    {"title": "Crime and Punishment", "author": "Fyodor Dostoevsky", "isbn": "9780143058144", "publisher": "Planet eBook", "year": 1866, "publication_date": d("1866-01-01"), "format": "E-Book", "genre": "Psychological Fiction", "summary": "A moral thriller about guilt and redemption.", "author_description": "Dostoevsky is known for philosophical psychological fiction.", "subjects": ["Literature", "Psychology", "Ethics"], "ebook_pdf_url": "https://www.planetebook.com/free-ebooks/crime-and-punishment.pdf"},
    {"title": "Biology 2e", "author": "Mary Ann Clark", "isbn": "", "publisher": "OpenStax", "year": 2018, "publication_date": d("2018-03-14"), "format": "E-Book", "genre": "Biology", "summary": "Introductory biology text covering cells, genetics, evolution, and ecology.", "author_description": "Mary Ann Clark co-authored open-access biology curriculum.", "subjects": ["Biology", "Life Sciences", "STEM"], "ebook_pdf_url": "https://assets.openstax.org/oscms-prodcms/media/documents/Biology2e-WEB.pdf"},
    {"title": "Concepts of Biology", "author": "Samantha Fowler", "isbn": "", "publisher": "OpenStax", "year": 2013, "publication_date": d("2013-01-01"), "format": "E-Book", "genre": "Biology", "summary": "Biology for non-majors with practical scientific literacy focus.", "author_description": "Samantha Fowler contributes to open science education.", "subjects": ["Biology", "General Education", "STEM"], "ebook_pdf_url": "https://assets.openstax.org/oscms-prodcms/media/documents/ConceptsofBiology-WEB.pdf"},
    {"title": "Chemistry 2e", "author": "Paul Flowers", "isbn": "", "publisher": "OpenStax", "year": 2019, "publication_date": d("2019-01-01"), "format": "E-Book", "genre": "Chemistry", "summary": "Foundational chemistry text with worked examples and applications.", "author_description": "Paul Flowers writes open educational chemistry resources.", "subjects": ["Chemistry", "Physical Sciences", "STEM"], "ebook_pdf_url": "https://assets.openstax.org/oscms-prodcms/media/documents/Chemistry2e-WEB.pdf"},
    {"title": "Calculus Volume 1", "author": "Gilbert Strang", "isbn": "", "publisher": "OpenStax", "year": 2016, "publication_date": d("2016-01-01"), "format": "E-Book", "genre": "Mathematics", "summary": "Limits, derivatives, and integrals with practical examples.", "author_description": "Gilbert Strang is known for clear mathematics instruction.", "subjects": ["Mathematics", "Calculus", "STEM"], "ebook_pdf_url": "https://assets.openstax.org/oscms-prodcms/media/documents/CalculusVolume1-OP.pdf"},
    {"title": "Introductory Statistics", "author": "Barbara Illowsky", "isbn": "", "publisher": "OpenStax", "year": 2017, "publication_date": d("2017-01-01"), "format": "E-Book", "genre": "Statistics", "summary": "Accessible statistics fundamentals for interpretation and inference.", "author_description": "Barbara Illowsky develops open statistics curriculum.", "subjects": ["Statistics", "Data Literacy", "STEM"], "ebook_pdf_url": "https://assets.openstax.org/oscms-prodcms/media/documents/IntroductoryStatistics-OP.pdf"},
    {"title": "Introductory Business Statistics", "author": "Thomas K. Tiemann", "isbn": "", "publisher": "OpenStax", "year": 2018, "publication_date": d("2018-01-01"), "format": "E-Book", "genre": "Business Analytics", "summary": "Statistics for business decisions, risk, and forecasting.", "author_description": "Thomas K. Tiemann contributes to open business education.", "subjects": ["Business", "Statistics", "Analytics"], "ebook_pdf_url": "https://assets.openstax.org/oscms-prodcms/media/documents/IntroductoryBusinessStatistics-OP.pdf"},
    {"title": "Clean Code", "author": "Robert C. Martin", "isbn": "9780132350884", "publisher": "Prentice Hall", "year": 2008, "publication_date": d("2008-08-11"), "format": "Hard Copy", "genre": "Software Engineering", "summary": "Practical principles for writing readable, maintainable software.", "author_description": "Robert C. Martin is known for software craftsmanship.", "subjects": ["Software Engineering", "Programming"]},
    {"title": "Design Patterns", "author": "Erich Gamma", "isbn": "9780201633610", "publisher": "Addison-Wesley", "year": 1994, "publication_date": d("1994-10-31"), "format": "Hard Copy", "genre": "Software Engineering", "summary": "Reusable object-oriented design solutions for common problems.", "author_description": "Erich Gamma co-authored the Gang of Four patterns book.", "subjects": ["Software Engineering", "Architecture"]},
    {"title": "The Pragmatic Programmer", "author": "Andrew Hunt", "isbn": "9780135957059", "publisher": "Addison-Wesley", "year": 2019, "publication_date": d("2019-09-13"), "format": "Hard Copy", "genre": "Software Engineering", "summary": "Actionable engineering habits for long-term developer effectiveness.", "author_description": "Andrew Hunt writes on software practice and developer growth.", "subjects": ["Software Engineering", "Professional Practice"]},
    {"title": "Database System Concepts", "author": "Abraham Silberschatz", "isbn": "9780078022159", "publisher": "McGraw Hill", "year": 2019, "publication_date": d("2019-01-01"), "format": "Hard Copy", "genre": "Computer Science", "summary": "Data modeling, SQL, transactions, and distributed databases.", "author_description": "Silberschatz authored widely used systems and database textbooks.", "subjects": ["Databases", "Computer Science"]},
    {"title": "Artificial Intelligence: A Modern Approach", "author": "Stuart Russell", "isbn": "9780134610993", "publisher": "Pearson", "year": 2020, "publication_date": d("2020-04-28"), "format": "Hard Copy", "genre": "Artificial Intelligence", "summary": "Comprehensive AI foundations from search to learning and ethics.", "author_description": "Stuart Russell is a leading AI researcher and educator.", "subjects": ["Artificial Intelligence", "Machine Learning", "Ethics"]},
    {"title": "Hands-On Machine Learning with Scikit-Learn, Keras, and TensorFlow", "author": "Aurelien Geron", "isbn": "9781492032649", "publisher": "O'Reilly", "year": 2019, "publication_date": d("2019-10-15"), "format": "Hard Copy", "genre": "Machine Learning", "summary": "Applied ML workflow from classical models to deep learning.", "author_description": "Aurelien Geron writes practical machine learning guides.", "subjects": ["Machine Learning", "Data Science"]},
    {"title": "The Psychology of Money", "author": "Morgan Housel", "isbn": "9780857197689", "publisher": "Harriman House", "year": 2020, "publication_date": d("2020-09-08"), "format": "Hard Copy", "genre": "Finance", "summary": "Behavior-driven guidance for wealth and risk decisions.", "author_description": "Morgan Housel writes on investing behavior and decision-making.", "subjects": ["Finance", "Behavioral Economics"]},
    {"title": "Thinking, Fast and Slow", "author": "Daniel Kahneman", "isbn": "9780374533557", "publisher": "Farrar, Straus and Giroux", "year": 2011, "publication_date": d("2011-10-25"), "format": "Hard Copy", "genre": "Psychology", "summary": "Dual-system thinking model for judgment and bias.", "author_description": "Daniel Kahneman was a Nobel laureate in behavioral economics.", "subjects": ["Psychology", "Decision Science"]},
]


class Command(BaseCommand):
    help = "Seed showcase catalog with rich metadata and free eBook PDF links."

    def add_arguments(self, parser):
        parser.add_argument(
            "--reset-demo",
            action="store_true",
            help="Delete previously generated demo copies (barcode prefix DEMO-) before reseeding.",
        )

    @transaction.atomic
    def handle(self, *args, **options):
        main_branch, _ = Branch.objects.get_or_create(name="Main Library")
        science_branch, _ = Branch.objects.get_or_create(name="Science Wing")
        digital_branch, _ = Branch.objects.get_or_create(name="Digital Hub")
        branches = [main_branch, science_branch, digital_branch]

        branch_shelves = {}
        for branch, codes in [
            (main_branch, ["A1", "A2", "A3"]),
            (science_branch, ["S1", "S2", "S3"]),
            (digital_branch, ["D1", "D2"]),
        ]:
            shelf_list = []
            for code in codes:
                shelf, _ = Shelf.objects.get_or_create(
                    branch=branch,
                    code=code,
                    defaults={"description": f"{branch.name} shelf {code}", "range_start": "A", "range_end": "Z"},
                )
                shelf_list.append(shelf)
            branch_shelves[branch.id] = shelf_list

        standard_rule, _ = LoanRule.objects.get_or_create(
            name="Standard", defaults={"loan_period_days": 14, "max_renewals": 2}
        )
        reference_rule, _ = LoanRule.objects.get_or_create(
            name="Reference", defaults={"loan_period_days": 7, "max_renewals": 1}
        )

        if options["reset_demo"]:
            BookCopy.objects.filter(barcode__startswith="DEMO-").delete()

        created_books = 0
        updated_books = 0
        created_copies = 0

        for index, item in enumerate(SHOWCASE_BOOKS, start=1):
            defaults = {
                "isbn": item.get("isbn", ""),
                "publisher": item.get("publisher", ""),
                "year": item.get("year"),
                "publication_date": item.get("publication_date"),
                "format": item.get("format", ""),
                "genre": item.get("genre", ""),
                "summary": item.get("summary", ""),
                "author_description": item.get("author_description", ""),
                "ebook_pdf_url": item.get("ebook_pdf_url", ""),
                "ebook_read_url": item.get("ebook_read_url", item.get("ebook_pdf_url", "")),
                "call_number": f"DEMO-{item.get('genre', 'GEN')[:3].upper()}-{index:03d}",
                "loan_rule": reference_rule if item.get("format", "").lower() == "e-book" else standard_rule,
            }
            book, created = Book.objects.update_or_create(
                title=item["title"],
                author=item["author"],
                defaults=defaults,
            )
            created_books += int(created)
            updated_books += int(not created)

            subject_objs = []
            for name in item.get("subjects", []):
                subject, _ = Subject.objects.get_or_create(name=name.strip())
                subject_objs.append(subject)
            book.subjects.set(subject_objs)

            branch = branches[(index - 1) % len(branches)]
            shelves = branch_shelves[branch.id]
            desired_copies = 1 if item.get("format", "").lower() == "e-book" else (2 + (index % 2))
            existing_count = BookCopy.objects.filter(book=book, barcode__startswith=f"DEMO-{book.id}-").count()
            for copy_idx in range(existing_count + 1, desired_copies + 1):
                shelf = shelves[(copy_idx - 1) % len(shelves)]
                BookCopy.objects.create(
                    book=book,
                    barcode=f"DEMO-{book.id}-{copy_idx:02d}",
                    status=BookCopy.Status.ON_SHELF,
                    condition="Good",
                    branch=branch,
                    shelf=shelf,
                )
                created_copies += 1

        self.stdout.write(
            self.style.SUCCESS(
                f"Catalog seed complete. created_books={created_books}, updated_books={updated_books}, created_copies={created_copies}, total_books={Book.objects.count()}"
            )
        )
