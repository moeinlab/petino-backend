import os
import unittest
from fastapi import HTTPException

os.environ.setdefault(
    "DATABASE_URL",
    "postgresql+asyncpg://petino:petino_pass@localhost:5432/petino",
)
os.environ.setdefault("JWT_SECRET", "test-secret-for-petino-unit-tests")

from app.services.center_admin import validate_document_content, validate_image_content


class UploadValidationTests(unittest.TestCase):
    def test_accepts_pdf_jpg_and_png_signatures(self) -> None:
        self.assertEqual(
            validate_document_content("license.pdf", "application/pdf", b"%PDF-1.7", 100),
            ".pdf",
        )
        self.assertEqual(
            validate_document_content("photo.jpg", "image/jpeg", b"\xff\xd8\xffdata", 100),
            ".jpg",
        )
        self.assertEqual(
            validate_document_content("photo.png", "image/png", b"\x89PNG\r\n\x1a\ndata", 100),
            ".png",
        )

    def test_accepts_jpeg_png_and_webp_images(self) -> None:
        self.assertEqual(
            validate_image_content("center.jpg", "image/jpeg", b"\\xff\\xd8\\xffdata", 100),
            ".jpg",
        )
        self.assertEqual(
            validate_image_content("service.png", "image/png", b"\\x89PNG\\r\\n\\x1a\\ndata", 100),
            ".png",
        )
        self.assertEqual(
            validate_image_content("service.webp", "image/webp", b"RIFFxxxxWEBPdata", 100),
            ".webp",
        )

    def test_rejects_unsupported_or_mismatched_image_uploads(self) -> None:
        with self.assertRaises(HTTPException):
            validate_image_content("image.gif", "image/gif", b"GIF89a", 100)
        with self.assertRaises(HTTPException):
            validate_image_content("image.jpg", "image/png", b"\\xff\\xd8\\xffdata", 100)
        with self.assertRaises(HTTPException):
            validate_image_content("image.png", "image/png", b"not-a-png", 100)

    def test_rejects_empty_or_oversized_images(self) -> None:
        with self.assertRaises(HTTPException):
            validate_image_content("image.jpg", "image/jpeg", b"", 100)
        with self.assertRaises(HTTPException):
            validate_image_content("image.jpg", "image/jpeg", b"\\xff\\xd8\\xffdata", 4)

    def test_rejects_mismatched_mime_type_and_file_signature(self) -> None:
        with self.assertRaises(HTTPException):
            validate_document_content("license.pdf", "image/jpeg", b"%PDF-1.7", 100)
        with self.assertRaises(HTTPException):
            validate_document_content("photo.jpg", "image/jpeg", b"not-a-jpeg", 100)

    def test_rejects_empty_or_oversized_files(self) -> None:
        with self.assertRaises(HTTPException):
            validate_document_content("license.pdf", "application/pdf", b"", 100)
        with self.assertRaises(HTTPException):
            validate_document_content("license.pdf", "application/pdf", b"%PDF-1.7", 4)


if __name__ == "__main__":
    unittest.main()
