from django.test import SimpleTestCase
from pypdf import PdfReader

from .pdf_generator import AIReportPDFGenerator


class AIReportPDFTests(SimpleTestCase):
    def test_generated_reports_can_be_read(self):
        report = {
            'execution_details': {'case_name': 'Login flow'},
            'statistics': {'completed': 123},
            'detailed_steps': [{'step_number': 1, 'action': 'Click submit'}],
            'metrics': {'total_steps': 456},
        }
        for kind, expected in [('summary', '123'), ('detailed', 'Click submit'), ('performance', '456')]:
            with self.subTest(kind=kind):
                stream = AIReportPDFGenerator(report, kind).generate()
                reader = PdfReader(stream, strict=True)
                text = '\n'.join(page.extract_text() for page in reader.pages)
                self.assertIn('Login flow', text)
                self.assertIn(expected, text)
