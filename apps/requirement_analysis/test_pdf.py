from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from django.test import SimpleTestCase
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.cidfonts import UnicodeCIDFont
from reportlab.pdfgen.canvas import Canvas

from .services import DocumentProcessor


class PDFDocumentTests(SimpleTestCase):
    def test_extract_multilingual_pages_in_order(self):
        with TemporaryDirectory() as directory:
            path = str(Path(directory) / 'requirements.pdf')
            pdf = Canvas(path)
            pdfmetrics.registerFont(UnicodeCIDFont('STSong-Light'))
            pdf.setFont('STSong-Light', 12)
            pdf.drawString(50, 700, '需求一：支持登录')
            pdf.showPage()
            pdf.showPage()  # 空白页不能中断后续文本提取
            pdf.drawString(50, 700, 'Requirement 2: Sign out')
            pdf.save()

            document = SimpleNamespace(document_type='pdf', file=SimpleNamespace(path=path))
            text = DocumentProcessor.extract_text(document)
            self.assertEqual(text.splitlines()[0], '需求一：支持登录')
            self.assertEqual(text.splitlines()[-1], 'Requirement 2: Sign out')

    def test_corrupt_pdf_returns_existing_error_message(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / 'corrupt.pdf'
            path.write_bytes(b'%PDF-1.7\ntruncated')
            with self.assertLogs('apps.requirement_analysis.services', level='ERROR'):
                text = DocumentProcessor.extract_text_from_pdf(str(path))
            self.assertTrue(text.startswith('PDF文本提取失败:'))
