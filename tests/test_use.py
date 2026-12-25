import http.server
import json
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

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


class Session(unittest.TestCase):
    """One hidden browser for all tests of a class."""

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
        done = subprocess.run([sys.executable, "-B", str(HERE.parent / "use.py"), str(self.home / "tester"), *step], capture_output=True, encoding="utf-8", timeout=180)
        assert done.returncode == code, done.stdout + done.stderr
        return done.stdout + done.stderr

    def page(self, body):
        """Opens a small page written here."""
        (self.home / "small.html").write_text(f'<!doctype html><html lang="en"><meta charset="utf-8"><title>Small</title><body style="margin:20px;font:16px Arial">{body}', encoding="utf-8")
        return self.do("open", str(self.home / "small.html"))


@unittest.skipUnless(use.find_browser(), "no browser on this computer")
class Using(Session):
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
        self.assertIn("list.txt", self.do("click", "Save the list") + self.do("wait", "2000"))
        self.assertEqual((self.home / "tester" / "saved" / "list.txt").read_text(), "ferns")
        said = self.do("click", "Next page")
        self.assertIn("Second page", said)
        self.assertIn("#second", said)

    def test_the_size_holds_between_steps(self):
        self.do("look")
        picture = sorted((self.home / "tester").glob("*.png"))[-1].read_bytes()
        self.assertEqual((int.from_bytes(picture[16:20], "big"), int.from_bytes(picture[20:24], "big")), (390, 740))


@unittest.skipUnless(use.find_browser(), "no browser on this computer")
class Seeing(Session):
    """What the testers are told matches what a person would see and can press."""

    def test_the_middle_of_what_can_be_seen_is_pressed(self):
        self.page("""<div style="width:230px">Read all of the long <a href="#a" onclick="out.textContent = 'Link'">terms and conditions of this shop</a> first</div>
            <b id="out"></b><button style="display:block;height:1500px;width:300px;padding:0" onclick="out.textContent = 'Card'"><span>Tall card</span><i>Fern</i></button>""")
        self.assertIn("Link", self.do("click", "terms and conditions of this shop"))
        self.assertIn("Card", self.do("click", "Tall cardFern"))

    def test_words_that_nobody_can_see(self):
        said = self.page("""<button><span style="position:absolute;width:1px;height:1px;overflow:hidden">For readers</span>X</button>
            <div style="max-height:0;overflow:hidden"><p>Closed part</p></div><shop-window></shop-window><p style="position:absolute;top:600px">Behind it</p>
            <div style="overflow:hidden;height:40px;width:120px;position:relative"><p style="white-space:nowrap;margin:0;overflow:hidden;text-overflow:ellipsis">A title that is far too long for its box</p>
            <div style="position:fixed;left:20px;top:400px">Pinned note</div></div>
            <div style="overflow:hidden;height:10px"><div style="position:absolute;top:450px">Free note</div></div>
            <script>customElements.define("shop-window", class extends HTMLElement { constructor() { super(); this.attachShadow({mode: "open"}).innerHTML =
              '<div style="position:fixed;z-index:5;left:0;top:590px;width:390px;height:80px;background:#fff">Dialog</div>'; } })</script>""")
        for words in ("For readers", "Closed part", "Behind it"):
            self.assertNotIn(words, said)
        for words in ("X", "Dialog", "A title that is far too long", "Pinned note", "Free note"):
            self.assertIn(words, said)

    def test_words_in_pieces_and_words_that_look_alike(self):
        self.page("""<button onclick="this.textContent = 'Gone for good'">Delete </button><p><label>When <input style="width:200px" oninput="1"></label></p>
            <p><button style="width:28px;padding:0" onclick="n.textContent = 'one'">★</button><button style="width:28px;padding:0">★</button><button style="width:28px;padding:0">★</button></p>
            <p id="n"></p><p><button lang="tr" style="text-transform:uppercase" onclick="n.textContent = 'cancelled'">iptal et</button></p>
            <p><button onclick="n.textContent = 'price'">1,250</button></p><p><input type="password" placeholder="Your password" onfocus="n.textContent = 'secret'"></p>
            <script>document.querySelector("button").append("3", " items")</script>""")
        self.assertIn("in 3 places", self.do("click", "★", code=2))
        self.assertIn("cancelled", self.do("click", "İPTAL ET"))
        self.assertIn("price", self.do("click", "1,250"))
        self.assertIn("secret", self.do("click", "Your password"))
        self.do("click", "When")
        self.assertIn("Gone for good", self.do("click", "Delete 3 items"))

    def test_what_happens_after_the_step(self):
        self.page("""<button onclick="setTimeout(() => out.textContent = 'Payment refused', 2500)">Pay</button> <button onclick="list.insertAdjacentHTML('beforeend', '<li>Fern')">Add</button>
            <b id="out"></b><ul id="list"><li>Fern</ul>""")
        self.assertIn("New on the screen: Fern", self.do("click", "Add"))
        self.assertIn("Payment refused", self.do("click", "Pay") + self.do("wait", "3000"))

    def test_keys_and_fields(self):
        self.page("""<input id="a" value="ab" autofocus><input type="date" id="d" onchange="out.textContent = this.value"><p id="out"></p>
            <p><button onclick="out.textContent = prompt('Name?', 'Fern')">Ask</button></p>""")
        self.do("click", "ab")
        self.do("press", "Home")
        self.do("press", ".")
        self.do("press", "(")
        self.assertIn(".(Cab", self.do("press", "Shift+c"))
        self.assertIn(".(C-20%ab", self.do("type", "-20%"))
        self.do("press", "Tab")
        self.assertRegex(self.do("type", "11112026"), "2026-11-11")
        self.assertIn("New on the screen: Fern", self.do("click", "Ask"))

    def test_the_right_list(self):
        times = "<option>10:00</option><option>11:00</option>"
        self.page(f"""<p>From <select onchange="out.textContent = 'from'">{times}</select></p><p>To <select id="to" onchange="out.textContent = 'to ' + this.value">{times}</select></p><p id="out"></p>""")
        said = self.do("choose", "11:00", code=2)
        self.assertIn("is in 2 lists", said)
        self.assertIn("to 11:00", self.do("choose", "11:00 in " + said.split("lists: ")[1].split("; ")[1].split(". ")[0]))
        self.assertIn("no list on the screen offers", self.do("choose", "12:00", code=2))

    def test_a_card_dragged_to_a_basket(self):
        self.page("""<div draggable="true" style="width:120px;padding:10px;background:#ddd">Card</div><div id="b" style="margin-top:80px;width:200px;padding:40px;background:#eee"
            ondragover="event.preventDefault()" ondrop="this.textContent = 'It is in'">Basket</div>""")
        self.assertIn("It is in", self.do("drag", "Card to Basket"))

    def test_a_drawing(self):
        (self.home / "drawing.svg").write_text('<svg xmlns="http://www.w3.org/2000/svg" width="300" height="200"><text x="20" y="50">Drawn words</text></svg>', encoding="utf-8")
        self.assertIn("Drawn words", self.do("open", str(self.home / "drawing.svg")))


@unittest.skipUnless(use.find_browser(), "no browser on this computer")
class Trouble(Session):
    """A page can do what it wants: the tester goes on, and nothing leaves this computer or shows up on the screen."""

    def test_a_live_site_stays_closed(self):
        asked = []

        class Site(http.server.BaseHTTPRequestHandler):
            def do_POST(self):
                asked.append((self.headers["Host"], "sent"))
                self.send_response(204)
                self.end_headers()

            def do_GET(self):
                asked.append((self.headers["Host"], self.path))
                away = f"http://127.0.0.2:{self.server.server_port}/live"
                self.send_response(302 if self.path == "/moved" else 200)
                self.send_header("Location" if self.path == "/moved" else "Content-Type", away if self.path == "/moved" else "text/html")
                self.end_headers()
                self.wfile.write(f'<p><a href="{away}">Order</a></p><p><a href="/moved">Old address</a></p><p><a href="/here">Here</a></p>'
                                 f"""<button onclick="fetch('{away}', {{method: 'POST', body: 'x'}}).catch(() => 0)">Send out</button>"""
                                 """<button onclick="fetch('/kept', {method: 'POST', body: 'x'})">Send here</button>"""
                                 f"""<button onclick="fetch('{away}?name=x').catch(() => 0)">Ask out</button> <a target="_blank" href="{away}">New window</a>
                                 <button onclick="window.open('{away}')">Pop up</button>
                                 <form method="post" target="_blank" action="{away}"><button>Order now</button></form>""".encode())

            def log_message(self, *_):
                pass

        with http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site) as site:
            threading.Thread(target=site.serve_forever, daemon=True).start()
            self.do("open", f"http://127.0.0.1:{site.server_port}/")
            for words in ("Order", "Old address", "New window", "Pop up", "Order now"):
                said = self.do("click", words)
                self.assertIn("so it stays closed", said)
                self.assertNotIn("Now at", said)
            self.assertIn("wanted to talk to http://127.0.0.2", self.do("click", "Send out") + self.do("look"))
            self.assertIn("wanted to talk to http://127.0.0.2", self.do("click", "Ask out") + self.do("look"))
            self.do("click", "Send here")
            self.assertIn((f"127.0.0.1:{site.server_port}", "sent"), asked)
            self.assertIn("/here", self.do("click", "Here"))
            site.shutdown()
        self.assertFalse([host for host, _ in asked if host.startswith("127.0.0.2")])

    def test_a_window_between_two_steps(self):
        self.page("""<button onclick="setTimeout(() => { alert('Saved'); out.textContent = confirm('Sure?') ? 'yes' : 'no' }, 3000)">Save</button> <b id="out"></b>""")
        self.do("click", "Save")
        time.sleep(12)
        said = self.do("look")
        self.assertIn("between two steps: Saved (answered: ok)", said)
        self.assertIn("between two steps: Sure? (answered: cancel)", said)
        self.assertIn("New on the screen: no", said)

    def test_another_window_does_not_end_the_round(self):
        self.page("""<a target="_blank" href="page.html">Help</a>""")
        self.assertIn("another window", self.do("click", "Help"))
        self.assertIn("did not change", self.do("look"))

    def test_a_page_that_is_stuck(self):
        self.page("""<button onclick="setTimeout(() => { for (;;); }, 1500)">Count</button>""")
        self.do("click", "Count")
        time.sleep(2)
        self.assertIn("Orders", self.do("open", str(self.home / "page.html")))

    def test_what_would_open_a_window_on_the_screen(self):
        self.page("""<a href="x-persona-test:hello">Write to us</a> <p><input type="file"></p>""")
        self.assertIn("This link opens another program: x-persona-test:hello", self.do("click", "Write to us"))
        self.do("click", "60,72")
        self.assertIn("This program cannot pick one", self.do("click", "60,72") + self.do("look"))

    def test_other_settings_need_a_new_start(self):
        self.assertIn("another --width", self.do("open", str(self.home / "page.html"), "--width", "800", code=2))
        self.assertIn("Orders", self.do("open", str(self.home / "page.html"), "--width", "390"))


class Rules(unittest.TestCase):
    def test_a_helper_that_is_gone(self):
        with socket.socket() as free:
            free.bind(("127.0.0.1", 0))
            port = free.getsockname()[1]
        with tempfile.TemporaryDirectory() as folder:
            note = Path(folder).resolve() / "open.json"
            for step in ("look", "close"):
                note.write_text(json.dumps({"port": port, "page": "x"}), encoding="utf-8")
                self.assertEqual(use.main([folder, step]), 2 if step == "look" else 0)
                self.assertFalse(note.exists())

    def test_a_note_that_is_closed_for_a_moment(self):
        with mock.patch.object(use.time, "sleep"), mock.patch.object(use.Path, "read_text", side_effect=[PermissionError, '{"port": 1}']):
            self.assertEqual(use.read(Path("open.json")), {"port": 1})

    def test_a_browser_that_is_not_there(self):
        with tempfile.TemporaryDirectory() as folder, mock.patch.object(use, "find_browser", lambda: str(Path(folder) / "gone.exe")):
            page = Path(folder) / "page.html"
            page.touch()
            start = time.monotonic()
            self.assertEqual(use.main([folder, "open", str(page)]), 2)
            self.assertLess(time.monotonic() - start, 5)

    def test_a_browser_in_the_current_folder_is_not_taken(self):
        with mock.patch.object(use.shutil, "which", lambda name: os.path.join(".", name)):
            found = use.find_browser({})
        self.assertTrue(found is None or os.path.isabs(found))

    def test_a_live_site_needs_a_yes(self):
        for address in ("https://example.com", "http://localhost.example.com/", "http://127.0.0.1.example.com", "http://localhost:80@example.com/"):
            with self.assertRaises(OSError):
                use.address_of(address, False)
        for address in ("http://localhost:3000/a", "http://127.0.0.1", "http://shop.test/", "http://localhost:3000?a=1", "http://localhost#b"):
            self.assertEqual(use.address_of(address, False), address)

    def test_nothing_open(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(use.main([folder, "click", "Add"]), 2)


if __name__ == "__main__":
    unittest.main()
