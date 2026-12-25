import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import use  # noqa: E402

PAGE = """<!doctype html><html lang="en"><meta charset="utf-8"><title>Shop</title><body style="margin:20px;font:16px Arial">
<h1 id="top">Orders</h1><p><input id="name" placeholder="Name of the plant"> <button onclick="list.append(name.value + ' added'); name.value = ''">Add</button></p>
<p id="list"></p><p><button aria-label="Secret" style="width:40px;height:40px" onclick="top.textContent = 'Pressed'"></button></p>
<p><button onclick="this.textContent = confirm('Delete all?') ? 'Deleted' : 'Kept'">Delete</button></p>
<p><select onchange="chosen.textContent = 'Size ' + this.value"><option>small</option><option>large</option></select> <b id="chosen"></b></p>
<p><button>Same</button> and far away <button style="margin-left:200px">Same</button></p>
<p><a download="list.txt" href="data:text/plain,ferns">Save the list</a> <a href="#second" onclick="top.textContent = 'Second page'">Next page</a></p>
<p style="margin-top:900px">The end of the page</p>
<script>var top = document.getElementById('top'), name = document.getElementById('name');</script></body></html>
""".replace("top.text", "document.getElementById('top').text").replace("name.value", "document.getElementById('name').value").replace(
    "<script>var top = document.getElementById('top'), name = document.getElementById('name');</script>", "")


@unittest.skipUnless(use.find_browser(), "no browser on this computer")
class Using(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.home = Path(tempfile.mkdtemp())
        (cls.home / "page.html").write_text(PAGE, encoding="utf-8")
        cls.do(cls, "open", str(cls.home / "page.html"), "--width", "390", "--height", "740")

    @classmethod
    def tearDownClass(cls):
        cls.do(cls, "close")
        assert not (cls.home / "tester" / "open.json").exists()
        shutil.rmtree(cls.home, ignore_errors=True)

    def do(self, *step, code=0):
        done = subprocess.run([sys.executable, str(HERE.parent / "use.py"), str(self.home / "tester"), *step], capture_output=True, encoding="utf-8", timeout=90)
        assert done.returncode == code, done.stdout + done.stderr
        return done.stdout + done.stderr

    def setUp(self):
        self.do("reload")

    def test_type_and_press(self):
        self.do("click", "Name of the plant")
        self.assertIn("New on the screen: fern", self.do("type", "fern"))
        self.assertIn("fern added", self.do("click", "Add"))
        self.do("click", "Name of the plant")
        self.do("type", "wrong")
        self.do("press", "Control+a")
        self.assertIn("Gone: wrong", self.do("press", "Backspace"))
        self.do("press", "Tab")
        self.assertIn("The words on the screen did not change", self.do("press", "Shift+Tab"))

    def test_only_what_can_be_seen(self):
        self.assertIn("cannot be seen", self.do("click", "Secret", code=2))
        self.assertIn("cannot be seen", self.do("click", "The end of the page", code=2))
        self.assertIn("The end of the page", self.do("scroll", "down"))
        self.do("scroll", "up")
        self.assertIn("in 2 places", self.do("click", "Same", code=2))

    def test_a_question_of_the_page(self):
        said = self.do("click", "Delete", "--answer", "cancel")
        self.assertIn("A window asked: Delete all?", said)
        self.assertIn("New on the screen: Kept", said)

    def test_lists_downloads_and_places(self):
        self.assertIn("Size large", self.do("choose", "large"))
        self.do("click", "Save the list")
        self.do("wait", "500")
        self.assertEqual((self.home / "tester" / "saved" / "list.txt").read_text(), "ferns")
        said = self.do("click", "Next page")
        self.assertIn("Second page", said)
        self.assertIn("#second", said)

    def test_the_size_holds_between_steps(self):
        self.do("look")
        picture = sorted((self.home / "tester").glob("*.png"))[-1].read_bytes()
        self.assertEqual((int.from_bytes(picture[16:20], "big"), int.from_bytes(picture[20:24], "big")), (390, 740))


class Rules(unittest.TestCase):
    def test_a_live_site_needs_a_yes(self):
        for address in ("https://example.com", "http://localhost.example.com/", "http://127.0.0.1.example.com"):
            with self.assertRaises(OSError):
                use.address_of(address, False)
        for address in ("http://localhost:3000/a", "http://127.0.0.1", "http://shop.test/"):
            self.assertEqual(use.address_of(address, False), address)

    def test_nothing_open(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(use.main([folder, "click", "Add"]), 2)


if __name__ == "__main__":
    unittest.main()
