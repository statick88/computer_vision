"""Run with Playwright and Chrome against Quarto-rendered docs (or CODE_LENS_DOCS)."""

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import re
import shutil
import tempfile
import threading
import unittest
from urllib.parse import urlsplit
from xml.etree import ElementTree

from playwright.sync_api import expect, sync_playwright

ROOT = Path(__file__).resolve().parents[1]
DOCS = Path(os.environ.get("CODE_LENS_DOCS", ROOT / "docs")).resolve()
SETUP = "SETUP.html"
LESSON = "modulos/modulo1/sesion1.html"
LAB = "lab-practicos/1_opencv_fundamentos.html"
COLAB_PAGES = {SETUP: 7, LESSON: 3, LAB: 1, "modulos/modulo1/sesion2.html": 3,
               "lab-practicos/2_caracteristicas_matching.html": 1}
QUIZ = "quizzes/quiz_modulo1.html"
PYTHON = "main pre.python"
LENS = "Ampliar detalle"
SCREENSHOT = 'main figure img:is([src*="/lupa-"], [src$="/colab-guia.svg"])'
SVG = "{http://www.w3.org/2000/svg}"


class QuietHandler(SimpleHTTPRequestHandler):
    def log_message(self, _format, *_args):
        pass


def contrast(rgb1, rgb2):
    def luminance(rgb):
        channels = [int(value) / 255 for value in re.findall(r"\d+", rgb)[:3]]
        return sum(weight * (value / 12.92 if value <= 0.04045 else ((value + 0.055) / 1.055) ** 2.4)
                   for weight, value in zip((0.2126, 0.7152, 0.0722), channels))

    lighter, darker = sorted((luminance(rgb1), luminance(rgb2)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


class CodeLensTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for path in (*COLAB_PAGES, QUIZ, "about.html"):
            if not (DOCS / path).is_file():
                raise FileNotFoundError(f"Missing rendered fixture: {DOCS / path}")
        scratch = cls.enterClassContext(tempfile.TemporaryDirectory(prefix="code-lens-"))
        site = Path(scratch) / "book"
        shutil.copytree(DOCS, site)
        cls.site = site
        # The rendered book may be preseeded; always serve the current lens assets.
        for asset in ("css/code-lens.css", "js/code-lens.js"):
            shutil.copyfile(ROOT / asset, site / asset)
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

    def controls(self, page):
        return page.get_by_role("button", name=re.compile(f"^{LENS}:"))

    def panel(self, page, button):
        return page.locator(f'#{button.get_attribute("aria-controls")}')

    def test_each_colab_figure_magnifies_its_own_screenshot_region(self):
        for path, count in COLAB_PAGES.items():
            with self.subTest(page=path):
                page = self.visit(path)
                controls = self.controls(page)
                expect(controls).to_have_count(count)
                expect(page.locator("button.code-lens-button")).to_have_count(count)
                self.assertEqual(len({button.get_attribute("aria-controls") for button in controls.all()}), count)
                for image in page.locator(SCREENSHOT).all():
                    button = self.controls(image.locator("xpath=ancestor::figure[1]"))
                    crop = self.panel(page, button).locator("svg")
                    expect(button).to_have_accessible_name(re.compile(f"^{LENS}: .+"))
                    expect(button).to_have_attribute("aria-pressed", "false")
                    expect(crop).to_be_hidden()
                    button.click()
                    expect(button).to_have_attribute("aria-pressed", "true")
                    expect(crop).to_be_visible()
                    expect(crop).to_have_accessible_name(image.get_attribute("alt"))
                    url = image.evaluate("e => e.src")
                    source = ElementTree.parse(self.site / urlsplit(url).path.lstrip("/")).getroot()
                    outline = source.find(f'{SVG}rect[@stroke="#ffd166"]')
                    coords = [float(outline.get(key)) for key in ("x", "y", "width", "height")]
                    self.assertEqual(list(map(float, crop.get_attribute("viewBox").split())), coords)
                    raster = crop.locator("image")
                    original = source.find(f"{SVG}image")
                    for key in ("x", "y", "width", "height"):
                        expect(raster).to_have_attribute(key, original.get(key))
                    original_href = original.get("href") or original.get("{http://www.w3.org/1999/xlink}href")
                    self.assertTrue(raster.get_attribute("href") == original_href, f"Wrong screenshot: {url}")
                    self.assertTrue(raster.evaluate("""async node => {
                        const image = new Image();
                        image.src = node.getAttribute('href');
                        await image.decode();
                        return image.naturalWidth > 0;
                    }"""))
                    normal_width = image.bounding_box()["width"] * coords[2] / float(source.get("width"))
                    display = crop.bounding_box()
                    self.assertGreater(display["width"], normal_width * 1.2)
                    self.assertAlmostEqual(display["height"], display["width"] * coords[3] / coords[2], delta=1)
                    button.click()
                    expect(crop).to_be_hidden()

    def test_unrelated_and_quiz_pages_have_no_controls(self):
        for path in ("about.html", QUIZ):
            with self.subTest(page=path):
                expect(self.visit(path).locator("button.code-lens-button")).to_have_count(0)

    def test_keyboard_zoom_changes_only_the_image_and_restores_focus(self):
        page = self.visit(SETUP)
        codes = page.locator(PYTHON).locator("code")

        def code_state():
            return codes.evaluate_all("nodes => nodes.map(e => [e.textContent, getComputedStyle(e).fontSize])")

        baseline = code_state()
        self.assertGreater(len(baseline), 1)
        button = self.controls(page).first
        neighbor = self.controls(page).nth(1)
        expect(button).to_be_visible()
        panel = self.panel(page, button)
        button.focus()
        page.keyboard.press("Enter")
        expect(panel).to_be_visible()
        expect(button).to_be_focused()
        expect(neighbor).to_have_attribute("aria-pressed", "false")
        self.assertEqual(code_state(), baseline)
        neighbor.focus()
        page.keyboard.press("Space")
        expect(panel).to_be_hidden()
        expect(neighbor).to_have_attribute("aria-pressed", "true")
        page.keyboard.press("Escape")
        expect(neighbor).to_have_attribute("aria-pressed", "false")
        expect(neighbor).to_be_focused()
        self.assertEqual(code_state(), baseline)

    def test_mobile_touch_and_local_overflow_with_dark_contrast(self):
        page = self.visit(LAB, viewport={"width": 390, "height": 844}, is_mobile=True, has_touch=True)
        button = self.controls(page).first
        expect(button).to_be_visible()
        self.assertGreaterEqual(button.bounding_box()["height"], 44)

        def tap_button():
            button.evaluate("e => e.scrollIntoView({ block: 'center' })")
            bounds = button.bounding_box()
            page.touchscreen.tap(bounds["x"] + bounds["width"] / 2, bounds["y"] + bounds["height"] / 2)

        tap_button()
        expect(button).to_have_attribute("aria-pressed", "true")
        crop = self.panel(page, button).locator("svg")
        expect(crop).to_be_visible()
        bounds = crop.bounding_box()
        self.assertGreaterEqual(bounds["x"], 0)
        self.assertLessEqual(bounds["x"] + bounds["width"], 390)
        self.assertGreaterEqual(contrast(*button.evaluate("""e => {
            const style = getComputedStyle(e); return [style.color, style.backgroundColor];
        }""")), 4.5)
        self.assertEqual(page.locator('main table.table').first.evaluate("e => getComputedStyle(e).overflowX"), "auto")
        self.assertEqual(page.evaluate("document.documentElement.scrollWidth"), 390)
        tap_button()
        expect(button).to_have_attribute("aria-pressed", "false")

    def test_existing_lightbox_shows_full_images_and_keeps_its_own_escape(self):
        page = self.visit(LESSON)
        lens = self.controls(page).first
        lens.click()
        for link in (page.locator('main a.lightbox:has(img[src*="/lupa-"])').first,
                     page.locator('main a.lightbox:not(:has(img[src*="/lupa-"]))').first):
            link.click()
            lightbox = page.locator("#glightbox-body")
            expect(lightbox).to_be_visible()
            expect(lightbox.locator(".gslide.current .gslide-image img")).to_have_attribute("src", link.get_attribute("href"))
            page.keyboard.press("Escape")
            expect(lightbox).to_be_hidden()
            expect(lens).to_have_attribute("aria-pressed", "true")

    def test_existing_copy_fullscreen_folding_and_source_still_work(self):
        page = self.visit(LESSON, permissions=["clipboard-read", "clipboard-write"])
        lens = self.controls(page).first
        lens.click()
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
        expect(lens).to_have_attribute("aria-pressed", "true")
        page.keyboard.press("Escape")
        expect(lens).to_have_attribute("aria-pressed", "false")


if __name__ == "__main__":
    unittest.main(verbosity=2)
