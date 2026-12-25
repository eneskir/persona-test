"""Use a page like a person: press what you see, type, look at the picture.

  python use.py FOLDER open page.html --width 390 --height 740
  python use.py FOLDER click "New order"        words that can be seen, or a place such as 640,300
  python use.py FOLDER type "Two ferns"
  python use.py FOLDER press Tab                also Enter, Escape, Backspace, Control+Z, Tab*5
  python use.py FOLDER choose "30 min"          in a list that opens when it is pressed; "30 min in 640,300" if several have it
  python use.py FOLDER hover 640,300            also: double, drag "A to B", scroll down, back, reload, wait 2000, look
  python use.py FOLDER close

Every step saves a picture in FOLDER and says which words appeared or went away since the last one. The page stays open
between the steps, in a hidden Chrome, Edge, Brave or Chromium with an empty profile, and closes by itself after 90
minutes. What the page downloads goes to FOLDER/saved. Each tester uses a folder of their own.
"""

import argparse
import base64
import contextlib
import json
import os
import re
import select
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request
from collections import Counter
from pathlib import Path

MINUTES = 90
WINDOW = {"width": 1280, "height": 800, "scale": 1.0, "dark": False, "web": False}
MEANWHILE, STUCK = "meanwhile.txt", "stuck"  # what the helper tells the next step, and a step the helper
KEYS = {"Tab": 9, "Enter": 13, "Escape": 27, "Space": 32, "Backspace": 8, "Delete": 46, "Home": 36, "End": 35, "PageUp": 33, "PageDown": 34,
        "ArrowLeft": 37, "ArrowUp": 38, "ArrowRight": 39, "ArrowDown": 40}
HELD = {"Alt": 1, "Control": 2, "Meta": 4, "Shift": 8}
LOCAL = re.compile(r"(?i)https?://(localhost|127\.0\.0\.1|\[::1\]|[\w.-]+\.(localhost|test))(:\d+)?([/?#]|$)")
LOOKS = ("Document", "Stylesheet", "Script", "Image", "Font", "Media")
NEEDS_TEXT = ("open", "click", "double", "type", "press", "choose", "hover", "drag", "scroll")


def find_browser(environ=os.environ):
    if environ.get("PERSONA_BROWSER"):
        return environ["PERSONA_BROWSER"]
    for name in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge", "brave-browser", "chrome", "msedge", "brave"):
        found = shutil.which(name)
        if found and os.path.isabs(found):  # not from the current folder, which may be a stranger's project
            return found
    roots = [environ.get(name) for name in ("PROGRAMFILES", "PROGRAMFILES(X86)", "LOCALAPPDATA")]
    places = [Path(root) / rest for root in roots if root for rest in (
        "Google/Chrome/Application/chrome.exe", "Microsoft/Edge/Application/msedge.exe",
        "BraveSoftware/Brave-Browser/Application/brave.exe", "Chromium/Application/chrome.exe")]
    places += [Path(f"/Applications/{name}.app/Contents/MacOS/{name}") for name in (
        "Google Chrome", "Microsoft Edge", "Brave Browser", "Chromium")]
    return next((str(place) for place in places if place.is_file()), None)


class Socket:
    """As much of a WebSocket as the browser's debugging port needs."""

    def __init__(self, port, path, timeout=30):
        self.plug = socket.create_connection(("127.0.0.1", port), timeout=timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        self.plug.sendall((f"GET {path} HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                           f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\n\r\n").encode())
        answer = b""
        while not answer.endswith(b"\r\n\r\n"):
            answer += self._take(1)
        if b" 101 " not in answer.split(b"\r\n")[0]:
            raise OSError("the browser refused the connection")

    def _take(self, count):
        data = bytearray()
        while len(data) < count:
            piece = self.plug.recv(min(count - len(data), 1 << 20))
            if not piece:
                raise OSError("the browser closed the connection")
            data += piece
        return bytes(data)

    def send(self, text):
        self.plug.sendall(frame(text.encode()))

    def receive(self):
        whole = b""
        while True:
            first, second = self._take(2)
            size = second & 127
            if size > 125:
                size = struct.unpack(">H", self._take(2))[0] if size == 126 else struct.unpack(">Q", self._take(8))[0]
            data = self._take(size)
            if first & 15 == 9:
                self.plug.sendall(frame(data, 10))
            elif first & 15 < 8:
                whole += data
                if first & 128:
                    return whole.decode()
            elif first & 15 == 8:
                raise OSError("the browser closed the connection")


def frame(data, kind=1):
    size = len(data)
    head = bytes([128 | kind]) + (bytes([128 | size]) if size < 126 else
                                  b"\xfe" + struct.pack(">H", size) if size < 65536 else b"\xff" + struct.pack(">Q", size))
    mask = os.urandom(4)
    return head + mask + bytes(byte ^ mask[i % 4] for i, byte in enumerate(data))


class Page:
    """One connection to the page that is open in the hidden browser."""

    def __init__(self, port, answer="ok", ident=None):
        self.count, self.answer, self.busy = 0, answer, set()
        self.ident = ident or windows(port)[-1]["id"]
        self.socket = Socket(port, f"/devtools/page/{self.ident}")

    def send(self, method, **values):
        self.count += 1
        self.socket.send(json.dumps({"id": self.count, "method": method, "params": values}))
        return self.count

    def call(self, method, patience=30, **values):
        mine = self.send(method, **values)
        self.socket.plug.settimeout(patience)
        while True:
            try:
                answer = json.loads(self.socket.receive())
            except TimeoutError:
                raise OSError(f"the page did not answer for {patience} seconds. If it is stuck, reload starts it again") from None
            if answer.get("id") == mine:
                if "error" in answer:
                    raise OSError(f"{method}: {answer['error'].get('message')}")
                return answer["result"]
            self.heard(answer.get("method"), answer.get("params", {}))

    def heard(self, event, values):
        """What the page tells on its own."""
        if event == "Page.frameStartedLoading":
            self.busy.add(values["frameId"])
        elif event in ("Page.frameStoppedLoading", "Page.frameDetached"):
            self.busy.discard(values["frameId"])
        elif event == "Page.javascriptDialogOpening":  # the page stands still until somebody answers
            print(f"A window asked: {values.get('message', '')[:200]} (answered: {self.answer})")
            self.reply(values, self.answer == "ok")

    def reply(self, values, yes):
        self.send("Page.handleJavaScriptDialog", accept=yes, promptText=values.get("defaultPrompt", ""))

    def run(self, script):
        answer = self.call("Runtime.evaluate", expression=script, returnByValue=True, awaitPromise=True)
        if "exceptionDetails" in answer:
            details = answer["exceptionDetails"]
            raise ValueError(details.get("exception", {}).get("description", details["text"]).split("\n")[0])
        return answer["result"].get("value")

    def settle(self):
        time.sleep(0.5)
        for _ in range(100):
            self.call("Page.getLayoutMetrics")  # takes in what happened meanwhile
            if not self.busy:
                return
            time.sleep(0.1)

    def mouse(self, kind, spot, **more):
        self.call("Input.dispatchMouseEvent", type=kind, x=spot[0], y=spot[1], **more)

    def click(self, spot, times=1):
        self.mouse("mouseMoved", spot)
        for turn in range(1, times + 1):
            self.mouse("mousePressed", spot, button="left", clickCount=turn)
            self.mouse("mouseReleased", spot, button="left", clickCount=turn)

    def press(self, text):
        name, times = re.fullmatch(r"(.+?)(?:\*(\d+))?", text).groups()
        *held, key = name.split("+") if len(name) > 1 else [name]
        if any(h not in HELD for h in held) or (key not in KEYS and len(key) != 1):
            raise ValueError(f"unknown key {name}: use one letter or {', '.join(KEYS)}, with {', '.join(HELD)} and + before it")
        bits = sum(HELD[h] for h in held)
        if len(key) == 1 and bits & 8:
            key = key.upper()
        typed = "" if bits & 7 else {"Enter": "\r", "Space": " "}.get(key, key if len(key) == 1 else "")
        plain_key = re.fullmatch("[A-Za-z0-9]", key)  # the number of any other sign would be the number of another key
        press = {"key": " " if key == "Space" else key, "windowsVirtualKeyCode": KEYS.get(key) or (ord(key.upper()) if plain_key else 0), "modifiers": bits,
                 "code": key if key in KEYS else (f"Digit{key}" if key.isdigit() else f"Key{key.upper()}") if plain_key else ""}
        edits = {"a": ["selectAll"], "z": ["undo"], "c": ["copy"], "v": ["paste"], "x": ["cut"]}.get(key.lower(), []) if bits in (2, 4) else []
        for _ in range(min(int(times or 1), 50)):
            self.call("Input.dispatchKeyEvent", type="keyDown", commands=edits, **press, **({"text": typed} if typed else {}))
            self.call("Input.dispatchKeyEvent", type="keyUp", **press)
            time.sleep(0.05)


class Keeper(Page):
    """Stays connected between the steps: holds the size, answers when nobody else does and keeps live sites closed."""

    def __init__(self, port, folder):
        super().__init__(port)
        self.folder, self.asked = folder, None

    def tell(self, line):
        with open(self.folder / MEANWHILE, "a", encoding="utf-8") as file:
            file.write(line + "\n")

    def heard(self, event, values):
        if event == "Page.javascriptDialogOpening":
            self.asked = time.monotonic() + 3, values  # a step that is running answers sooner
        elif event == "Page.javascriptDialogClosed":
            self.asked = None
        elif event == "Page.fileChooserOpened":
            self.tell("A window to pick a file opened. This program cannot pick one.")
        elif event == "Fetch.requestPaused":
            address, asked = values["request"]["url"], {"requestId": values["requestId"]}
            outside = address.lower().startswith("http") and not LOCAL.match(address)
            goes = values["frameId"] == self.ident and values.get("resourceType") == "Document"
            # A test build may talk to the real service. Only what a page needs to look right may come from there.
            sends = values["request"]["method"] != "GET" or values.get("resourceType") not in LOOKS
            if outside and (goes or sends):
                self.tell(f"The page wanted to {'go' if goes else 'talk'} to {address[:200]}. That is not on this computer, so it stays closed.")
                self.send("Fetch.failRequest", errorReason="Aborted", **asked)
            else:
                self.send("Fetch.continueRequest", **asked)

    def watch(self, program):
        end = time.monotonic() + MINUTES * 60
        while program.poll() is None and time.monotonic() < end:
            if self.asked and time.monotonic() > self.asked[0]:
                values, self.asked = self.asked[1], None
                yes = values.get("type") == "alert"
                self.tell(f"A window asked between two steps: {values.get('message', '')[:200]} (answered: {'ok' if yes else 'cancel'})")
                self.reply(values, yes)
            if (self.folder / STUCK).exists():  # only a connection from before can still end the script of the page
                (self.folder / STUCK).unlink()
                self.send("Runtime.terminateExecution")
            if select.select([self.socket.plug], [], [], 0.5)[0]:
                event = json.loads(self.socket.receive())
                self.heard(event.get("method"), event.get("params", {}))


INSIDE = """const inside = root => [...root.querySelectorAll("*")].flatMap(e => e.shadowRoot ? [e, ...inside(e.shadowRoot)] : [e]);"""

# The words on the screen, each with its place. A field shows what is in it, a password shows nothing.
SEE = r"""(() => { %s
  const found = [], up = e => e.assignedSlot || e.parentNode || e.host;
  const holds = (a, b) => { for (; b; b = up(b)) if (a === b) return true; return false; };
  const cut = (r, e, wide = innerWidth, high = innerHeight) => {   // what is left of a box after the window and the boxes around it have cut it off
    let [left, top, right, bottom] = [Math.max(r.left, innerWidth - wide), Math.max(r.top, innerHeight - high), Math.min(r.right, wide), Math.min(r.bottom, high)], loose = false;
    for (; right - left > 2 && bottom - top > 2; e = up(e)) {
      if (!e || e === document.body || e === document.documentElement) return [left, top, right, bottom];
      if (e.nodeType !== 1) continue;
      const s = getComputedStyle(e), passed = loose && s.position === "static";   // position: absolute leaves such a parent
      if (!passed && s.overflow !== "visible" && !/^(inline|contents)$/.test(s.display)) {
        const b = e.getBoundingClientRect();
        [left, top, right, bottom] = [Math.max(left, b.left), Math.max(top, b.top), Math.min(right, b.right), Math.min(bottom, b.bottom)];
      }
      if (s.position === "fixed") e = document.body;
      else if (!passed) loose = s.position === "absolute";
      if (e === document.body && right - left > 2 && bottom - top > 2) return [left, top, right, bottom];
    }
  };
  const add = (words, rects, e) => {
    words = words.trim().replace(/\s+/g, " ");
    if (!words || !e.checkVisibility({opacityProperty: true, visibilityProperty: true})) return;
    let box; for (const r of rects) if (box = cut(r, e)) break;   // the first line that can be seen
    if (!box) return;
    const x = (box[0] + box[2]) / 2, y = (box[1] + box[3]) / 2;
    let top = document.elementFromPoint(x, y);
    for (let deeper; (deeper = top?.shadowRoot?.elementFromPoint(x, y)) && deeper !== top;) top = deeper;
    if (top && !holds(top, e) && !holds(e, top) && !holds(top.closest("label"), e)) return;   // something lies over it
    found.push([words, ...[x, y, (box[2] - box[0]) * (box[3] - box[1]), ...box].map(Math.round)]);
  };
  const lines = n => { const range = document.createRange(); range.selectNodeContents(n); return [...range.getClientRects()]; };
  const shown = e => {   // without the words that are there for screen readers only
    let words = e.innerText || ""; const all = document.createTreeWalker(e, NodeFilter.SHOW_TEXT);
    for (let n; n = all.nextNode();) if (n.data.trim() && !lines(n).some(r => cut(r, n.parentElement, 1e6, 1e6))) words = words.replace(n.data.trim(), "");
    return words;
  };
  for (const e of inside(document.body || document)) {
    if (/^(SCRIPT|STYLE|NOSCRIPT|OPTION)$/.test(e.tagName)) continue;
    if (/^(INPUT|TEXTAREA)$/.test(e.tagName)) { if (!/^(hidden|checkbox|radio)$/.test(e.type)) add((e.type === "password" ? "" : e.value) || (e.value ? "" : e.placeholder) || "", e.getClientRects(), e); }
    else if (e.tagName === "SELECT") add(e.selectedOptions[0]?.text || "", e.getClientRects(), e);
    else for (const n of e.childNodes) if (n.nodeType === 3 && n.data.trim()) add(n.data, lines(n), e);
    if (/^(BUTTON|A|LABEL)$/.test(e.tagName) && e.childNodes.length > 1) add(shown(e), e.getClientRects(), e);
  }
  return found; })()""" % INSIDE

# Chooses in the one list that offers the words, or in the one at the given place. More than one: their places.
CHOOSE = """((wanted, spot) => { %s
  const same = text => text.trim().replace(/\\s+/g, " ").toLowerCase() === wanted.trim().replace(/\\s+/g, " ").toLowerCase();
  const lists = inside(document.body).filter(e => e.tagName === "SELECT" && !e.disabled).map(e => [e, [...e.options].find(o => !o.disabled && same(o.text)), e.getBoundingClientRect()])
    .filter(([e, option, r]) => option && r.width && r.bottom > 0 && r.top < innerHeight && (!spot || r.left <= spot[0] && spot[0] <= r.right && r.top <= spot[1] && spot[1] <= r.bottom));
  if (lists.length !== 1) return lists.map(([e, option, r]) => [Math.round(r.left + r.width / 2), Math.round(r.top + r.height / 2)]);
  const [[list, option]] = lists;
  list.focus(); option.selected = true;
  for (const kind of ["input", "change"]) list.dispatchEvent(new Event(kind, {bubbles: true}));
  return true; })""" % INSIDE

# A mailto: link would open the mail program on the user's screen.
OUTSIDE = """addEventListener("click", event => {
  const link = event.composedPath().find(e => typeof e.protocol === "string" && e.href);
  if (link && !/^(https?|file|data|blob|javascript|about)?:$/.test(link.protocol)) {
    event.preventDefault(); alert("This link opens another program: " + link.href.slice(0, 150)); } }, true)"""


# A second window is not watched, so what leads outside opens in the first one, where it is stopped and named.
ONE_WINDOW = r"""(() => {
  const outside = to => { try { const url = new URL(to, document.baseURI); return /^https?:$/.test(url.protocol)
    && !/^(localhost|127\.0\.0\.1|\[::1\]|[\w.-]+\.(localhost|test))$/i.test(url.hostname); } catch { return false; } };
  const open = window.open, submit = HTMLFormElement.prototype.submit;
  window.open = function (to, ...rest) { if (!to || !outside(to)) return open.call(this, to, ...rest); location.href = to; return null; };
  HTMLFormElement.prototype.submit = function () { if (outside(this.action)) this.target = "_self"; return submit.call(this); };
  addEventListener("submit", event => { const by = event.submitter;
    if (outside(by?.hasAttribute("formaction") ? by.formAction : event.target.action)) { event.target.target = "_self"; by?.removeAttribute("formtarget"); } });
  addEventListener("click", event => { const link = event.composedPath().find(e => e.href && e.target);
    if (link && outside(link.href)) link.target = "_self"; }, true);
})()"""


def windows(port):
    """The windows of the hidden browser, the first one last."""
    direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with direct.open(f"http://127.0.0.1:{port}/json/list", timeout=10) as answer:
        return [window for window in json.load(answer) if window["type"] == "page"]


def alive(port):
    try:
        socket.create_connection(("127.0.0.1", port), timeout=10).close()
    except ConnectionRefusedError:
        return False
    except OSError:  # slow is not gone
        pass
    return True


def plain(text):
    """Upper and lower case count as the same, also for the Turkish i."""
    return " ".join(text.split()).lower().replace("\u0307", "").replace("\u0131", "i")


def place(page, text):
    """Where the words are on the screen. A person cannot press what is not there."""
    seen, wanted = page.run(SEE), plain(text)
    hits = [s for s in seen if plain(s[0]) == wanted]
    if not hits and re.fullmatch(r"\s*\d+(\.\d+)?\s*,\s*\d+(\.\d+)?\s*", text):
        return [float(part) for part in text.split(",")]
    spots = []
    for _, x, y, _, left, top, right, bottom in sorted(hits or [s for s in seen if wanted in plain(s[0])], key=lambda s: s[3]):
        if not any(left <= a <= right and top <= b <= bottom for a, b in spots):  # the button around words that are already in the list
            spots.append((x, y))
    if not spots:
        raise ValueError(f'"{text}" cannot be seen on the screen. Look at the picture, scroll, or give the place as x,y')
    if len(spots) > 1:
        places = "; ".join(f"{x},{y}" for x, y in sorted(spots, key=lambda s: s[::-1]))
        raise ValueError(f'"{text}" can be seen in {len(spots)} places: {places}. Give one of them')
    return spots[0]


def step(page, kind, text):
    if kind in ("click", "double"):
        page.click(place(page, text), 2 if kind == "double" else 1)
    elif kind == "hover":
        page.mouse("mouseMoved", place(page, text))
    elif kind == "drag":
        if " to " not in text:
            raise ValueError('drag needs two places: "Fern to Basket" or "100,200 to 400,200"')
        start, end = (place(page, part) for part in text.split(" to ", 1))
        page.mouse("mouseMoved", start)
        page.mouse("mousePressed", start, button="left", clickCount=1)
        for part in (*range(1, 11), 10):  # the last one twice: the first only enters the place, the second may drop there
            page.mouse("mouseMoved", [a + (b - a) * part / 10 for a, b in zip(start, end)], button="left", buttons=1)
        page.mouse("mouseReleased", end, button="left", clickCount=1)
    elif kind == "type":
        if page.run('/^(date|time|month|week|datetime-local)$/.test(document.activeElement?.type)'):
            for letter in text:  # these fields take keys only
                page.press(letter)
        else:
            page.call("Input.insertText", text=text)
    elif kind == "press":
        page.press(text)
    elif kind == "choose":
        words, spot = (re.fullmatch(r"(.+) in (\d+), ?(\d+)", text) or [None, text, None]), None
        if words[2]:
            text, spot = words[1], [int(words[2]), int(words[3])]
        chosen = page.run(f"{CHOOSE}({json.dumps(text)}, {json.dumps(spot)})")
        if not chosen:
            raise ValueError(f'no list {"there" if spot else "on the screen"} offers "{text}"')
        if chosen is not True:
            places = "; ".join(f"{x},{y}" for x, y in chosen)
            raise ValueError(f'"{text}" is in {len(chosen)} lists: {places}. Say in which one: choose "{text} in {chosen[0][0]},{chosen[0][1]}"')
    elif kind == "scroll":
        if text not in ("down", "up"):
            raise ValueError("scroll down or scroll up")
        wide, high = page.run("[innerWidth, innerHeight]")
        page.mouse("mouseWheel", [wide / 2, high / 2], deltaX=0, deltaY=high * (0.8 if text == "down" else -0.8))
    elif kind == "back":
        page.run("history.back()")
    elif kind == "reload":
        page.call("Page.reload")
    elif kind == "wait":
        time.sleep(min(int(text or 1000), 20000) / 1000)


def meanwhile(folder):
    """What happened between the steps, or was kept from happening."""
    try:
        (folder / MEANWHILE).replace(folder / "told.txt")
        print((folder / "told.txt").read_text(encoding="utf-8"), end="")
        (folder / "told.txt").unlink()
    except OSError:  # nothing, or it is being written: then the next step says it
        pass


def downloads(folder):
    return sorted(file.name for file in (folder / "saved").iterdir() if file.suffix not in (".crdownload", ".tmp"))


def show(page, port, folder, before):
    """The picture after the step, and what a person would notice since the last one."""
    for _ in range(50):
        if not list((folder / "saved").glob("*.crdownload")):
            break
        time.sleep(0.1)
    now = {"words": [s[0] for s in page.run(SEE)], "address": page.run("location.href"), "saved": downloads(folder), "windows": len(windows(port))}
    meanwhile(folder)
    if now["address"] != before["address"]:
        print(f"Now at: {now['address']}")
    if now["windows"] > before["windows"]:
        print("The page opened another window. This program stays in the first one.")
    for name in now["saved"]:
        if name not in before["saved"]:
            print(f"Saved: {folder / 'saved' / name}")
    old, new = Counter(before["words"]), Counter(now["words"])
    for title, words in (("New on the screen", list(new - old)), ("Gone", list(old - new))):
        if words:
            print(f"{title}: {' | '.join(word[:80] for word in words[:25])}{' ...' if len(words) > 25 else ''}")
    if old == new:
        print("The words on the screen did not change.")
    page.call("Page.bringToFront")  # a window that the page opened hides it, and a hidden page has no picture
    name = folder / f"{len(list(folder.glob('[0-9][0-9][0-9].png'))) + 1:03}.png"
    name.write_bytes(base64.b64decode(page.call("Page.captureScreenshot", format="png")["data"]))
    print(f"Picture: {name}")
    (folder / "last.json").write_text(json.dumps(now), encoding="utf-8")


def keep(folder, given):
    """Runs beside the tester: holds the browser open in the chosen size and cleans up after it."""
    profile = Path(tempfile.mkdtemp(prefix="persona-profile-"))
    note, told, program = folder / "open.json", profile / "DevToolsActivePort", None
    try:
        program = subprocess.Popen(
            [given.browser, "--headless=new", "--remote-debugging-port=0", f"--user-data-dir={profile}", "--no-first-run",
             "--no-default-browser-check", "--disable-extensions", "--disable-sync", "--hide-scrollbars", "about:blank"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(400):
            try:
                port = int(told.read_text().split()[0])
                break
            except (OSError, IndexError):  # not there yet, or the browser is still writing it
                time.sleep(0.1)
        else:
            raise OSError("the browser did not start")
        page = Keeper(port, folder)  # the size holds as long as this connection does
        page.call("Emulation.setDeviceMetricsOverride", width=given.width, height=given.height, deviceScaleFactor=given.scale, mobile=False)
        page.call("Emulation.setEmulatedMedia", features=[{"name": "prefers-color-scheme", "value": "dark" if given.dark else "light"}])
        page.call("Browser.setDownloadBehavior", behavior="allow", downloadPath=str(folder / "saved"))
        page.call("Page.enable")
        page.call("Page.setInterceptFileChooserDialog", enabled=True)
        page.call("Page.addScriptToEvaluateOnNewDocument", source=OUTSIDE, worldName="persona")
        if not given.web:
            page.call("Page.addScriptToEvaluateOnNewDocument", source=ONE_WINDOW)
            page.call("Fetch.enable", patterns=[{"urlPattern": "*", "resourceType": "Document"}, {"urlPattern": "http*"}])
        ready = folder / "open.part"
        ready.write_text(json.dumps({"port": port, "page": page.ident, **{name: getattr(given, name) or usual for name, usual in WINDOW.items()}}))
        ready.replace(note)
        page.watch(program)
    except (OSError, ValueError):
        pass
    finally:
        if program:
            program.kill()
            with contextlib.suppress(subprocess.TimeoutExpired):  # on a busy computer it can take minutes to be gone
                program.wait(20)
        note.unlink(missing_ok=True)  # before the profile, which can take a while: the folder is free now
        for _ in range(100):
            shutil.rmtree(profile, ignore_errors=True)
            if not profile.exists():
                break
            time.sleep(0.2)


def read(note):
    """What stands in open.json. Right after it was written, Windows can still keep it closed for a moment."""
    for _ in range(50):
        try:
            return json.loads(note.read_text())
        except PermissionError:
            time.sleep(0.1)
    raise OSError(f"cannot read {note}")


def start(folder, given):
    browser = find_browser()
    if not browser:
        raise OSError("no Chrome, Edge, Brave or Chromium found; set PERSONA_BROWSER to the program")
    if not shutil.which(browser):
        raise OSError(f"no program at {browser}")
    (folder / "saved").mkdir(parents=True, exist_ok=True)
    (folder / MEANWHILE).unlink(missing_ok=True)
    apart = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}
    wanted = {name: getattr(given, name) or usual for name, usual in WINDOW.items()}
    helper = subprocess.Popen(
        [sys.executable, str(Path(__file__).resolve()), str(folder), "keep", "--browser", browser,
         *(f"--{name}={value}" for name, value in wanted.items() if not isinstance(value, bool)),
         *(f"--{name}" for name, value in wanted.items() if value is True)],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **apart)
    for _ in range(600):
        if (folder / "open.json").is_file():
            return
        if helper.poll() is not None:
            break
        time.sleep(0.1)
    raise OSError("the browser did not start")


def close(folder, port, ident):
    note = folder / "open.json"
    try:
        Page(port, ident=ident).call("Browser.close")
    except OSError:
        pass
    for turn in range(600):
        if not note.exists():
            print("closed")
            return
        if turn % 50 == 49 and not alive(port):  # nobody is left to take the note away
            note.unlink(missing_ok=True)
        time.sleep(0.1)
    raise OSError("the browser is still open after a minute, try again")


def address_of(text, web):
    if re.match(r"(?i)https?://", text):
        if not LOCAL.match(text) and not web:
            raise OSError("this address is not on this computer. Testers do not press things on a live site; add --web if the user agreed")
        return text
    file = Path(text).resolve()
    if not file.is_file():
        raise OSError(f"no such page: {text}")
    return file.as_uri()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder", type=Path, help="the tester's own folder")
    parser.add_argument("step", choices=[*NEEDS_TEXT, "back", "reload", "wait", "look", "close", "keep"], metavar="step")
    parser.add_argument("text", nargs="?", default="")
    parser.add_argument("--width", type=int, help="1280 if you leave it out")
    parser.add_argument("--height", type=int, help="800 if you leave it out")
    parser.add_argument("--scale", type=float, help="for 200%% zoom: half the width and height, and --scale 2")
    parser.add_argument("--dark", action="store_true", help="tell the page that the user prefers dark")
    parser.add_argument("--answer", choices=["ok", "cancel"], default="ok", help="what to answer if the page asks something in a small window")
    parser.add_argument("--web", action="store_true", help="allow an address that is not on this computer")
    parser.add_argument("--browser", help=argparse.SUPPRESS)
    argv = list(sys.argv[1:] if argv is None else argv)
    words = argv[2] if len(argv) > 2 and argv[1] in NEEDS_TEXT and re.match("-(?!-)", argv[2]) else None
    if words:  # "-20%" is a text and no option
        argv[2] = "words"
    given = parser.parse_args(argv)
    given.text = words or given.text
    folder = given.folder.resolve()
    if given.step in NEEDS_TEXT and not given.text:
        parser.error(f"{given.step} needs a text")
    if given.step == "keep":
        keep(folder, given)
        return 0
    note = folder / "open.json"
    try:
        opened = read(note) if note.is_file() else None
        if opened and given.step == "close":
            close(folder, opened["port"], opened["page"])
            return 0
        if opened and not alive(opened["port"]):
            note.unlink(missing_ok=True)
            opened = None
        before = {"words": [], "address": "", "saved": [], "windows": 1}
        if given.step == "open":
            address = address_of(given.text, given.web or opened and opened["web"])
            other = [f"--{name}" for name in WINDOW if opened and getattr(given, name) and getattr(given, name) != opened[name]]
            if other:
                raise OSError(f"this folder is already open with another {', '.join(other)}. Close it first")
            if not opened:
                start(folder, given)
                opened = read(note)
            before["saved"] = downloads(folder)
            (folder / "last.json").unlink(missing_ok=True)
        elif not opened:
            raise OSError("nothing is open in this folder, begin with: open")
        elif (folder / "last.json").is_file():
            before = json.loads((folder / "last.json").read_text(encoding="utf-8"))
        page = Page(opened["port"], given.answer, opened["page"])
        if given.step in ("open", "reload"):
            try:
                page.call("Runtime.evaluate", patience=10, expression="1")
            except OSError:
                (folder / STUCK).touch()
        page.call("Page.enable")
        if given.step == "open":
            answer = page.call("Page.navigate", url=address)
            if answer.get("errorText"):
                meanwhile(folder)
                raise OSError(f"cannot open {given.text}: {answer['errorText']}")
            if "loaderId" not in answer:  # the same page at another #part: load it afresh
                page.call("Page.reload")
        else:
            step(page, given.step, given.text)
        page.settle()
        show(page, opened["port"], folder, before)
        return 0
    except (OSError, ValueError) as problem:
        print(f"use: {problem}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
