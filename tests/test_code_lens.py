"""After quarto render --to html --no-execute, run python tests/test_code_lens.py with Playwright and Chrome."""

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
import os
from pathlib import Path
import re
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
QUIZ = "quizzes/quiz_modulo1.html"
PYTHON = "main pre.python"
LENS = "Ampliar código"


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
        for path in (SETUP, LESSON, LAB, QUIZ, "about.html"):
            if not (DOCS / path).is_file():
                raise FileNotFoundError(f"Missing rendered fixture: {DOCS / path}")
        scratch = cls.enterClassContext(tempfile.TemporaryDirectory(prefix="code-lens-"))
        site = Path(scratch) / "book"
        shutil.copytree(DOCS, site)
        for path in (SETUP, LESSON, LAB, QUIZ, "about.html"):
            file = site / path
            html = file.read_text(encoding="utf-8")
            if path == "about.html":
                # Neither lookalike domains nor links outside main qualify a page.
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
        return page.get_by_role("button", name=LENS, exact=True)

    def font_size(self, code):
        return code.evaluate("element => parseFloat(getComputedStyle(element).fontSize)")

    def test_controls_belong_only_to_python_blocks_in_colab_content(self):
        for path in (SETUP, LESSON, LAB):
            with self.subTest(page=path):
                page = self.visit(path)
                blocks = page.locator(PYTHON)
                self.assertGreater(blocks.count(), 0)
                controls = page.locator("main button.code-lens-button")
                expect(controls).to_have_count(blocks.count())
                for button in controls.all():
                    expect(button).to_have_attribute("aria-pressed", "false")
                    self.assertTrue(button.evaluate("""button => {
                        const block = document.getElementById(button.getAttribute('aria-controls'));
                        return block?.matches('main pre.python') &&
                            !button.closest('pre, .code-copy-outer-scaffold') &&
                            (button.compareDocumentPosition(block) & Node.DOCUMENT_POSITION_FOLLOWING) !== 0;
                    }"""))
                self.assertEqual(len({button.get_attribute("aria-controls") for button in controls.all()}),
                                 blocks.count())

    def test_unrelated_and_quiz_pages_have_no_controls(self):
        for path in ("about.html", QUIZ):
            with self.subTest(page=path):
                expect(self.controls(self.visit(path))).to_have_count(0)

    def test_keyboard_zoom_restores_same_code_with_escape_and_button(self):
        page = self.visit(SETUP)
        code = page.locator(PYTHON).first.locator("code")
        neighbor = page.locator(PYTHON).nth(1).locator("code")
        button = self.controls(page).first
        baseline = self.font_size(code)
        neighbor_size = self.font_size(neighbor)
        original = code.inner_text()
        expect(button).to_be_visible()
        button.focus()
        page.keyboard.press("Enter")
        expect(button).to_have_attribute("aria-pressed", "true")
        expect(button).to_be_focused()
        self.assertGreaterEqual(self.font_size(code), baseline * 1.2)
        self.assertEqual(self.font_size(neighbor), neighbor_size)
        self.assertEqual(code.inner_text(), original)
        page.keyboard.press("Escape")
        expect(button).to_have_attribute("aria-pressed", "false")
        expect(button).to_be_focused()
        self.assertEqual(self.font_size(code), baseline)
        page.keyboard.press("Space")
        expect(button).to_have_attribute("aria-pressed", "true")
        button.click()
        expect(button).to_have_attribute("aria-pressed", "false")
        self.assertEqual(self.font_size(code), baseline)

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
        pre = page.locator(PYTHON).first
        code = pre.locator("code")
        background = pre.evaluate("e => getComputedStyle(e).backgroundColor")
        self.assertGreaterEqual(contrast(code.evaluate("e => getComputedStyle(e).color"), background), 4.5)
        for color in code.locator("span span").evaluate_all("nodes => [...new Set(nodes.map(e => getComputedStyle(e).color))]"):
            self.assertGreaterEqual(contrast(color, background), 4.5, f"{color} on {background}")
        self.assertGreaterEqual(contrast(*button.evaluate("""e => {
            const style = getComputedStyle(e); return [style.color, style.backgroundColor];
        }""")), 4.5)
        self.assertTrue(pre.evaluate("""e => {
            for (let node = e; node && node !== e.closest('main'); node = node.parentElement) {
                if (['auto', 'scroll'].includes(getComputedStyle(node).overflowX) &&
                    node.scrollWidth > node.clientWidth && node.getBoundingClientRect().right <= innerWidth) {
                    node.scrollLeft = 50;
                    return node.scrollLeft > 0;
                }
            }
            return false;
        }"""))
        tap_button()
        expect(button).to_have_attribute("aria-pressed", "false")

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
        expect(source.get_by_role("button", name=LENS, exact=True)).to_have_count(0)
        source.locator(".btn-close").click()
        expect(source).to_be_hidden()
        expect(lens).to_have_attribute("aria-pressed", "true")
        page.keyboard.press("Escape")
        expect(lens).to_have_attribute("aria-pressed", "false")


if __name__ == "__main__":
    unittest.main(verbosity=2)
