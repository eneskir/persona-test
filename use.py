"""Use a page like a person: press what you see, type, look at the picture.

  python use.py FOLDER open page.html --width 390 --height 740
  python use.py FOLDER click "New order"        words that can be seen, or a place such as 640,300
  python use.py FOLDER type "Two ferns"
  python use.py FOLDER press Tab                also Enter, Escape, Backspace, Control+Z, Tab*5
  python use.py FOLDER choose "30 min"          in a list that opens when it is pressed
  python use.py FOLDER hover 640,300            also: double, drag "A to B", scroll down, back, reload, wait 2000, look
  python use.py FOLDER close

Every step saves a picture in FOLDER and says which words appeared or went away. The page stays open between the
steps, in a hidden Chrome, Edge, Brave or Chromium with an empty profile, and closes by itself after 90 minutes.
What the page downloads goes to FOLDER/saved. Each tester uses a folder of their own.
"""

import argparse
import base64
import json
import os
import re
import shutil
import socket
import struct
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

MINUTES = 90
KEYS = {"Tab": 9, "Enter": 13, "Escape": 27, "Space": 32, "Backspace": 8, "Delete": 46, "Home": 36, "End": 35, "PageUp": 33, "PageDown": 34,
        "ArrowLeft": 37, "ArrowUp": 38, "ArrowRight": 39, "ArrowDown": 40}
HELD = {"Alt": 1, "Control": 2, "Meta": 4, "Shift": 8}
LOCAL = re.compile(r"(?i)https?://(localhost|127\.0\.0\.1|\[::1\]|[\w.-]+\.(localhost|test))(:\d+)?(/|$)")
NEEDS_TEXT = ("open", "click", "double", "type", "press", "choose", "hover", "drag", "scroll")


def find_browser(environ=os.environ):
    if environ.get("PERSONA_BROWSER"):
        return environ["PERSONA_BROWSER"]
    for name in ("google-chrome", "chromium", "chromium-browser", "microsoft-edge", "brave-browser", "chrome", "msedge", "brave"):
        if shutil.which(name):
            return shutil.which(name)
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

    def __init__(self, port, answer="ok"):
        self.count, self.answer, self.loading = 0, answer, False
        self.socket = Socket(port, "/" + windows(port)[-1]["webSocketDebuggerUrl"].split("/", 3)[3])

    def call(self, method, **values):
        self.count += 1
        mine = self.count
        self.socket.send(json.dumps({"id": mine, "method": method, "params": values}))
        while True:
            try:
                answer = json.loads(self.socket.receive())
            except TimeoutError:
                raise OSError("the page did not answer for 30 seconds") from None
            if answer.get("method") == "Page.frameStartedLoading":
                self.loading = True
            if answer.get("method") == "Page.loadEventFired":
                self.loading = False
            if answer.get("method") == "Page.javascriptDialogOpening":  # the page stands still until somebody answers
                print(f"A window asked: {answer['params'].get('message', '')[:200]} (answered: {self.answer})")
                self.count += 1
                self.socket.send(json.dumps({"id": self.count, "method": "Page.handleJavaScriptDialog", "params": {"accept": self.answer == "ok"}}))
            if answer.get("id") == mine:
                if "error" in answer:
                    raise OSError(f"{method}: {answer['error'].get('message')}")
                return answer["result"]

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
            if not self.loading:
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
        typed = "" if bits & 7 else {"Enter": "\r", "Space": " "}.get(key, key if len(key) == 1 else "")
        press = {"key": " " if key == "Space" else key, "code": key if key in KEYS else f"Key{key.upper()}",
                 "windowsVirtualKeyCode": KEYS.get(key) or ord(key.upper()), "modifiers": bits}
        edits = {"a": ["selectAll"], "z": ["undo"], "c": ["copy"], "v": ["paste"], "x": ["cut"]}.get(key.lower(), []) if bits in (2, 4) else []
        for _ in range(min(int(times or 1), 50)):
            self.call("Input.dispatchKeyEvent", type="keyDown", commands=edits, **press, **({"text": typed} if typed else {}))
            self.call("Input.dispatchKeyEvent", type="keyUp", **press)
            time.sleep(0.05)


# The words on the screen, each with its place. A field shows what is in it, a password shows nothing.
SEE = r"""(() => {
  const inside = root => [...root.querySelectorAll("*")].flatMap(e => e.shadowRoot ? [e, ...inside(e.shadowRoot)] : [e]);
  const found = [];
  const add = (words, r, e) => {
    words = words.trim().replace(/\s+/g, " ");
    if (!words || r.width <= 2 || r.height <= 2 || r.right <= 0 || r.bottom <= 0 || r.left >= innerWidth || r.top >= innerHeight) return;
    if (!e.checkVisibility({opacityProperty: true, visibilityProperty: true})) return;
    const x = r.left + r.width / 2, y = r.top + r.height / 2, top = document.elementFromPoint(x, y);
    if (top && !top.contains(e) && !e.contains(top) && !top.shadowRoot && !top.closest("label")?.contains(e)) return;   // something lies over it
    found.push([words, Math.round(x), Math.round(y), Math.round(r.width * r.height)]);
  };
  for (const e of inside(document.body)) {
    if (/^(SCRIPT|STYLE|NOSCRIPT|OPTION)$/.test(e.tagName)) continue;
    if (/^(INPUT|TEXTAREA)$/.test(e.tagName)) { if (!/^(hidden|password|checkbox|radio)$/.test(e.type)) add(e.value || e.placeholder || "", e.getBoundingClientRect(), e); }
    else if (e.tagName === "SELECT") add(e.selectedOptions[0]?.text || "", e.getBoundingClientRect(), e);
    else for (const n of e.childNodes) if (n.nodeType === 3 && n.data.trim()) {
      const range = document.createRange(); range.selectNodeContents(n); add(n.data, range.getBoundingClientRect(), e); }
    if (/^(BUTTON|A|LABEL)$/.test(e.tagName) && e.children.length) add(e.innerText || "", e.getBoundingClientRect(), e);
  }
  return found; })()"""

CHOOSE = """(wanted => { for (const list of document.querySelectorAll("select")) {
  const r = list.getBoundingClientRect(), option = [...list.options].find(o => o.text.trim().toLowerCase() === wanted.trim().toLowerCase());
  if (!option || list.disabled || option.disabled || !r.width || r.bottom <= 0 || r.top >= innerHeight) continue;
  list.focus(); list.value = option.value;
  for (const kind of ["input", "change"]) list.dispatchEvent(new Event(kind, {bubbles: true}));
  return true; } return false; })"""


def windows(port):
    """The windows of the hidden browser, the first one last."""
    direct = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    with direct.open(f"http://127.0.0.1:{port}/json/list", timeout=10) as answer:
        return [window for window in json.load(answer) if window["type"] == "page"]


def place(page, text):
    """Where the words are on the screen. A person cannot press what is not there."""
    if re.fullmatch(r"\s*\d+(\.\d+)?\s*,\s*\d+(\.\d+)?\s*", text):
        return [float(part) for part in text.split(",")]
    seen, wanted = page.run(SEE), " ".join(text.split()).lower()
    hits = [s for s in seen if s[0].lower() == wanted] or [s for s in seen if wanted in s[0].lower()]
    spots = []
    for _, x, y, size in sorted(hits, key=lambda s: s[3]):  # the words themselves come before the button around them
        if all(abs(x - a) > 40 or abs(y - b) > 12 for a, b in spots):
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
        for part in range(1, 11):
            page.mouse("mouseMoved", [a + (b - a) * part / 10 for a, b in zip(start, end)], button="left", buttons=1)
        page.mouse("mouseReleased", end, button="left", clickCount=1)
    elif kind == "type":
        page.call("Input.insertText", text=text)
    elif kind == "press":
        page.press(text)
    elif kind == "choose":
        if not page.run(f"{CHOOSE}({json.dumps(text)})"):
            raise ValueError(f'no list on the screen offers "{text}"')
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


def show(page, folder, before):
    """The picture after the step, and what a person would notice."""
    after = page.run(SEE)
    old, new = ({s[0] for s in side} for side in (before, after))
    for title, words in (("New on the screen", [s[0] for s in after if s[0] not in old]), ("Gone", [s[0] for s in before if s[0] not in new])):
        words = list(dict.fromkeys(words))
        if words:
            print(f"{title}: {' | '.join(word[:80] for word in words[:25])}{' ...' if len(words) > 25 else ''}")
    if old == new:
        print("The words on the screen did not change.")
    name = folder / f"{len(list(folder.glob('[0-9][0-9][0-9].png'))) + 1:03}.png"
    name.write_bytes(base64.b64decode(page.call("Page.captureScreenshot", format="png")["data"]))
    print(f"Picture: {name}")


def keep(folder, given):
    """Runs beside the tester: holds the browser open in the chosen size and cleans up after it."""
    profile = Path(tempfile.mkdtemp(prefix="persona-profile-"))
    program = subprocess.Popen(
        [given.browser, "--headless=new", "--remote-debugging-port=0", f"--user-data-dir={profile}", "--no-first-run",
         "--no-default-browser-check", "--disable-extensions", "--disable-sync", "--hide-scrollbars", "about:blank"],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    note, told = folder / "open.json", profile / "DevToolsActivePort"
    try:
        for _ in range(200):
            try:
                port = int(told.read_text().split()[0])
                break
            except (OSError, IndexError):  # not there yet, or the browser is still writing it
                time.sleep(0.1)
        else:
            raise OSError("the browser did not start")
        page = Page(port)  # the size holds as long as this connection does
        page.call("Emulation.setDeviceMetricsOverride", width=given.width, height=given.height, deviceScaleFactor=given.scale, mobile=False)
        page.call("Emulation.setEmulatedMedia", features=[{"name": "prefers-color-scheme", "value": "dark" if given.dark else "light"}])
        page.call("Browser.setDownloadBehavior", behavior="allow", downloadPath=str(folder / "saved"))
        ready = folder / "open.part"
        ready.write_text(json.dumps({"port": port}))
        ready.replace(note)
        program.wait(MINUTES * 60)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        pass
    finally:
        program.kill()
        program.wait()
        for _ in range(30):
            shutil.rmtree(profile, ignore_errors=True)
            if not profile.exists():
                break
            time.sleep(0.2)
        note.unlink(missing_ok=True)


def start(folder, given):
    browser = find_browser()
    if not browser:
        raise OSError("no Chrome, Edge, Brave or Chromium found; set PERSONA_BROWSER to the program")
    (folder / "saved").mkdir(parents=True, exist_ok=True)
    apart = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}
    subprocess.Popen(
        [sys.executable, str(Path(__file__).resolve()), str(folder), "keep", "--browser", browser, "--width", str(given.width),
         "--height", str(given.height), "--scale", str(given.scale), *(["--dark"] if given.dark else [])],
        stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **apart)
    for _ in range(300):
        if (folder / "open.json").is_file():
            return
        time.sleep(0.1)
    raise OSError("the browser did not start")


def close(folder, port):
    try:
        Page(port).call("Browser.close")
    except OSError:
        pass
    for _ in range(100):
        if not (folder / "open.json").exists():
            break
        time.sleep(0.1)
    print("closed")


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
    parser.add_argument("--width", type=int, default=1280)
    parser.add_argument("--height", type=int, default=800)
    parser.add_argument("--scale", type=float, default=1, help="for 200%% zoom: half the width and height, and --scale 2")
    parser.add_argument("--dark", action="store_true", help="tell the page that the user prefers dark")
    parser.add_argument("--answer", choices=["ok", "cancel"], default="ok", help="what to answer if the page asks something in a small window")
    parser.add_argument("--web", action="store_true", help="allow an address that is not on this computer")
    parser.add_argument("--browser", help=argparse.SUPPRESS)
    given = parser.parse_args(argv)
    folder = given.folder.resolve()
    if given.step in NEEDS_TEXT and not given.text:
        parser.error(f"{given.step} needs a text")
    if given.step == "keep":
        keep(folder, given)
        return 0
    note = folder / "open.json"
    try:
        if given.step == "open":
            address = address_of(given.text, given.web)
            if not note.is_file():
                start(folder, given)
        elif not note.is_file():
            raise OSError("nothing is open in this folder, begin with: open")
        port = json.loads(note.read_text())["port"]
        if given.step == "close":
            close(folder, port)
            return 0
        page = Page(port, given.answer)
        page.call("Page.enable")
        before, others, there = page.run(SEE), len(windows(port)), page.run("location.href")
        saved = {file.name for file in (folder / "saved").iterdir()}
        if given.step == "open":
            problem = page.call("Page.navigate", url=address).get("errorText")
            if problem:
                raise OSError(f"cannot open {given.text}: {problem}")
        else:
            step(page, given.step, given.text)
        page.settle()
        here = page.run("location.href")
        if here != there:
            print(f"Now at: {here}")
        if len(windows(port)) > others:
            print("The page opened another window. This program stays in the first one.")
        for file in sorted((folder / "saved").iterdir()):
            if file.name not in saved and file.suffix != ".crdownload":
                print(f"Saved: {file}")
        show(page, folder, before)
        return 0
    except (OSError, ValueError) as problem:
        print(f"use: {problem}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    for stream in (sys.stdout, sys.stderr):
        stream.reconfigure(encoding="utf-8", errors="replace")
    sys.exit(main())
