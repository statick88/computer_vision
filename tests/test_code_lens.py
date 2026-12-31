"""Run with Playwright and Chrome against Quarto-rendered docs (or CODE_LENS_DOCS)."""

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import shutil
import tempfile
import threading
import unittest

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
DOCS = Path(os.environ.get("CODE_LENS_DOCS", ROOT / "docs")).resolve()
SETUP = "SETUP.html"
LESSON = "modulos/modulo1/sesion1.html"
LAB = "lab-practicos/1_opencv_fundamentos.html"
COLAB_PAGES = {
    "modulos/modulo5/sesion11.html": 2,
    "modulos/modulo5/sesion12.html": 6,
    "lab-practicos/9_vit_multimodal.html": 4,
    "modulos/modulo4/sesion10.html": 4,
    "lab-practicos/8_tracking_video.html": 4,
    "modulos/modulo4/sesion9.html": 5,
    "lab-practicos/7_segmentacion_unet.html": 3,
    "modulos/modulo3/sesion7.html": 7,
    "lab-practicos/5_yolo_inferencia.html": 3,
    "modulos/modulo3/sesion6.html": 5,
    "modulos/modulo3/sesion8.html": 4, "lab-practicos/6_yolo_custom.html": 3,
               "modulos/modulo2/sesion5.html": 5, "lab-practicos/4_transfer_learning.html": 4,
               "modulos/modulo2/sesion4.html": 5, "lab-practicos/3_cnn_pytorch.html": 2,
               "modulos/modulo2/sesion3.html": 6,
               SETUP: 7, LESSON: 3, LAB: 1, "modulos/modulo1/sesion2.html": 3,
               "lab-practicos/2_caracteristicas_matching.html": 1}
QUIZ = "quizzes/quiz_modulo1.html"
PYTHON = "main pre.python"
SCREENSHOT = 'main figure img:is([src*="/lupa-"], [src$="/colab-guia.svg"])'


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, _format, *_args):
        pass


class CodeLensTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for path in (*COLAB_PAGES, QUIZ, "about.html"):
            if not (DOCS / path).is_file():
                raise FileNotFoundError(f"Missing rendered fixture: {DOCS / path}")
        scratch = cls.enterClassContext(tempfile.TemporaryDirectory(prefix="code-lens-"))
        site = Path(scratch) / "book"
        shutil.copytree(DOCS, site)
        for path in (SETUP, "about.html"):
            file = site / path
            html = file.read_text(encoding="utf-8")
            if path == "about.html":
                # Links and copiable code alone must not create any zoom controls.
                html = html.replace("</main>", '<a href="https://colab.research.google.com.example.org/">'
                                    'Lookalike</a><pre class="python"><code>pass</code></pre></main>'
                                    '<a href="https://colab.research.google.com/">Outside main</a>', 1)
            if path == SETUP:
                html = html.replace("</main>", '</main><pre class="python"><code>pass</code></pre>', 1)
            file.write_text(html, encoding="utf-8")
        server = cls.enterClassContext(ThreadingHTTPServer(("127.0.0.1", 0), partial(QuietHandler, directory=site)))
        cls.origin = f"http://127.0.0.1:{server.server_port}"
        worker = threading.Thread(target=server.serve_forever)
        worker.start()
        cls.addClassCleanup(worker.join)
        cls.addClassCleanup(server.shutdown)
        playwright = cls.enterClassContext(sync_playwright())
        cls.browser = playwright.chromium.launch(channel="chrome")
        cls.addClassCleanup(cls.browser.close)

    def visit(self, path, **options):
        context = self.browser.new_context(**options)
        self.addCleanup(context.close)
        context.route("**/*", lambda route: route.continue_()
                      if route.request.url.startswith(self.origin + "/") else route.abort())
        page = context.new_page()
        page.set_default_timeout(5000)
        page.goto(f"{self.origin}/{path}", wait_until="load")
        return page

    def test_colab_figures_keep_context_without_duplicate_crops(self):
        for path, count in COLAB_PAGES.items():
            with self.subTest(page=path):
                page = self.visit(path)
                images = page.locator(SCREENSHOT)
                expect(images).to_have_count(count)
                for image in images.all():
                    self.assertTrue(image.evaluate("async e => { await e.decode(); return !!e.closest('a.lightbox'); }"))
                self.assertEqual(page.locator('.code-lens-button, .code-lens-crop').count(), 0)
                expect(page.locator('main')).not_to_contain_text('Ampliar detalle')
                self.assertFalse(page.evaluate("performance.getEntriesByType('resource').some(r => r.name.endsWith('/js/code-lens.js'))"))

    def test_unrelated_and_quiz_pages_have_no_controls(self):
        for path in ("about.html", QUIZ):
            with self.subTest(page=path):
                expect(self.visit(path).locator("button.code-lens-button")).to_have_count(0)

    def test_keyboard_opens_the_complete_cell_and_escape_closes_it(self):
        page = self.visit(SETUP)
        link = page.locator('main a.lightbox:has(img[src$="/colab-guia.svg"])')
        link.focus()
        page.keyboard.press("Enter")
        box = page.locator("#glightbox-body")
        expect(box.locator(".gslide.current img")).to_have_attribute("src", link.get_attribute("href"))
        page.keyboard.press("Escape")
        expect(box).to_be_hidden()

    def test_mobile_touch_keeps_table_overflow_local(self):
        page = self.visit(LAB, viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        image = page.locator(SCREENSHOT).first
        image.tap()
        expect(page.locator("#glightbox-body")).to_be_visible()
        page.keyboard.press("Escape")
        expect(page.locator("#glightbox-body")).to_be_hidden()
        self.assertEqual(page.locator('main table.table').first.evaluate("e => getComputedStyle(e).overflowX"), "auto")
        self.assertEqual(page.evaluate("document.documentElement.scrollWidth"), 390)

    def test_existing_lightbox_shows_full_images_and_keeps_its_own_escape(self):
        page = self.visit(LESSON)
        for link in (page.locator('main a.lightbox:has(img[src*="/lupa-"])').first,
                     page.locator('main a.lightbox:not(:has(img[src*="/lupa-"]))').first):
            link.click()
            lightbox = page.locator("#glightbox-body")
            expect(lightbox).to_be_visible()
            expect(lightbox.locator(".gslide.current .gslide-image img")).to_have_attribute("src", link.get_attribute("href"))
            page.keyboard.press("Escape")
            expect(lightbox).to_be_hidden()

    def test_existing_copy_fullscreen_folding_and_source_still_work(self):
        page = self.visit(LESSON, permissions=["clipboard-read", "clipboard-write"])
        first = page.locator(PYTHON).first
        copy = first.locator("xpath=ancestor::div[contains(@class, 'code-copy-outer-scaffold')][1]").locator(".code-copy-button")
        first.hover()
        copy.click()
        self.assertEqual(page.evaluate("navigator.clipboard.readText()"), first.locator("code").inner_text())
        expect(page.locator(".code-copy-button-tooltip")).to_be_hidden()
        first.hover()
        first.locator(".fullscreen-button a").click()
        fullscreen = page.locator("#fullscreen-box")
        expect(fullscreen).to_be_visible()
        expect(fullscreen.locator("code")).to_contain_text("import cv2")
        fullscreen.locator(".fullscreen-button a").click()
        expect(fullscreen).to_be_hidden()
        summary = page.get_by_text("Ver respuestas", exact=True)
        details = summary.locator("..")
        self.assertFalse(details.evaluate("e => e.open"))
        summary.click()
        self.assertTrue(details.evaluate("e => e.open"))
        summary.click()
        self.assertFalse(details.evaluate("e => e.open"))
        page.locator("#quarto-code-tools-source").click()
        source = page.locator("#quarto-embedded-source-code-modal")
        expect(source).to_be_visible()
        expect(source.locator("button.code-lens-button")).to_have_count(0)
        source.locator(".btn-close").click()
        expect(source).to_be_hidden()


if __name__ == "__main__":
    unittest.main(verbosity=2)
