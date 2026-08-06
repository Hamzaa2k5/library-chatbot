from datetime import date

from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from .models import Book, BookCopy, Branch, LoanRule, Shelf, Subject


class CatalogApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = get_user_model().objects.create_user(
            username="user", password="pass"
        )
        self.staff = get_user_model().objects.create_user(
            username="staff", password="pass", is_staff=True
        )

        self.branch = Branch.objects.create(name="Main")
        self.shelf = Shelf.objects.create(
            branch=self.branch, code="A1", range_start="A", range_end="C"
        )
        self.subject = Subject.objects.create(name="Science")
        self.loan_rule = LoanRule.objects.create(
            name="Standard", loan_period_days=14, max_renewals=2
        )

        self.book = Book.objects.create(
            title="The Martian",
            author="Andy Weir",
            isbn="9780143127550",
            summary="A stranded astronaut fights to survive on Mars.",
            author_description="Andy Weir writes hard-science fiction with engineering detail.",
            publication_date=date(2014, 2, 11),
            ebook_pdf_url="https://example.com/martian.pdf",
            ebook_read_url="https://example.com/martian-read",
            loan_rule=self.loan_rule,
        )
        self.book.subjects.add(self.subject)
        self.copy = BookCopy.objects.create(
            book=self.book,
            barcode="COPY-001",
            status=BookCopy.Status.ON_SHELF,
            branch=self.branch,
            shelf=self.shelf,
        )

        self.book2 = Book.objects.create(
            title="Mars Chronicles",
            author="Andy Weir",
            isbn="1111111111",
            summary="Another Mars story.",
        )
        self.book2.subjects.add(self.subject)

    def test_search_returns_results_facets_and_why(self):
        response = self.client.get("/api/v1/catalog/search/?q=Martian")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["results"])
        self.assertIn("facets", data)
        self.assertIn("why_this_result", data["results"][0])
        self.assertIn("ebook_pdf_url", data["results"][0])
        self.assertIn("publication_date", data["results"][0])
        self.assertIn("author_description", data["results"][0])

    def test_search_filters_include_why_this_result(self):
        response = self.client.get("/api/v1/catalog/search/?title=Martian")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertTrue(data["results"])
        self.assertIn("title", data["results"][0]["why_this_result"]["matched_fields"])

    def test_search_zero_results_returns_suggestions(self):
        response = self.client.get("/api/v1/catalog/search/?q=Martan")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertFalse(data["results"])
        self.assertTrue(data["suggestions"])

    def test_detail_includes_required_fields(self):
        response = self.client.get(f"/api/v1/catalog/books/{self.book.id}/")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertIn("call_number", data)
        self.assertIn("copies", data)
        self.assertIn("loan_rule", data)
        self.assertIn("author_description", data)
        self.assertIn("publication_date", data)
        self.assertIn("ebook_pdf_url", data)
        self.assertIn("ebook_read_url", data)

    def test_scan_by_barcode_and_isbn_and_shelf_range(self):
        response = self.client.get("/api/v1/catalog/scan/?code=COPY-001")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["type"], "copy")

        response = self.client.get("/api/v1/catalog/scan/?code=9780143127550")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["type"], "isbn")

        response = self.client.get("/api/v1/catalog/scan/?code=A-C")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["type"], "shelf_range")

    def test_staff_only_create(self):
        payload = {"title": "New Book", "author": "Auth"}
        response = self.client.post("/api/v1/catalog/books/", payload, format="json")
        self.assertIn(response.status_code, [401, 403])

    def test_duplicate_detection(self):
        self.client.force_authenticate(user=self.staff)
        payload = {"title": "Another", "author": "A", "isbn": "9780143127550"}
        response = self.client.post("/api/v1/catalog/books/", payload, format="json")
        self.assertEqual(response.status_code, 409)
        data = response.json()
        self.assertEqual(data["error"], "duplicate")
        self.assertIn("options", data)

    def test_duplicate_resolution_link_copy(self):
        self.client.force_authenticate(user=self.staff)
        payload = {
            "title": "Another",
            "author": "A",
            "isbn": "9780143127550",
            "duplicate_action": "link_copy",
            "copy": {
                "barcode": "COPY-002",
                "status": BookCopy.Status.ON_SHELF,
                "branch": self.branch.id,
                "shelf": self.shelf.id,
            },
        }
        response = self.client.post("/api/v1/catalog/books/", payload, format="json")
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data["action"], "link_copy")
        self.assertEqual(data["copy"]["barcode"], "COPY-002")

    def test_duplicate_resolution_replace(self):
        self.client.force_authenticate(user=self.staff)
        payload = {
            "title": "The Martian",
            "author": "Andy Weir",
            "isbn": "9780143127550",
            "summary": "Updated summary",
            "duplicate_action": "replace",
        }
        response = self.client.post("/api/v1/catalog/books/", payload, format="json")
        self.assertEqual(response.status_code, 200)
        data = response.json()
        self.assertEqual(data["action"], "replace")
        self.assertEqual(data["book"]["summary"], "Updated summary")

    def test_feeds_trending_and_new_arrivals(self):
        self.client.force_authenticate(user=self.staff)
        response = self.client.patch(
            f"/api/v1/catalog/copies/{self.copy.id}/",
            {"status": BookCopy.Status.LOANED},
            format="json",
        )
        self.assertEqual(response.status_code, 200)

        response = self.client.get("/api/v1/catalog/feeds/trending/")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["results"])

        response = self.client.get("/api/v1/catalog/feeds/new-arrivals/")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(response.json()["results"])

    def test_staff_create_allows_extended_book_metadata(self):
        self.client.force_authenticate(user=self.staff)
        payload = {
            "title": "Extended Metadata Book",
            "author": "Metadata Author",
            "summary": "Detailed summary text.",
            "author_description": "Author background text.",
            "publication_date": "2020-05-01",
            "ebook_pdf_url": "https://example.com/sample.pdf",
            "ebook_read_url": "https://example.com/sample-read",
            "subjects": ["Testing", "Metadata"],
        }
        response = self.client.post("/api/v1/catalog/books/", payload, format="json")
        self.assertEqual(response.status_code, 201)
        data = response.json()
        self.assertEqual(data["author_description"], payload["author_description"])
        self.assertEqual(data["publication_date"], payload["publication_date"])
        self.assertEqual(data["ebook_pdf_url"], payload["ebook_pdf_url"])
        self.assertEqual(data["ebook_read_url"], payload["ebook_read_url"])
