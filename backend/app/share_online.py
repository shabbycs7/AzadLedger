"""Put the demonstration on the internet with one public link:  python -m app.share_online

The app keeps running on this computer. Cloudflare's free tool "cloudflared" makes a public https link to it, without an account.
The link works while this window is open. The next time it is a new link.
"""
import ctypes
import os
import re
import shutil
import socket
import subprocess
import sys
import threading
import time
import urllib.request
from pathlib import Path

BACKEND = Path(__file__).resolve().parent.parent
ROOT = BACKEND.parent
SITE = ROOT / "frontend" / "dist"
TOOL = BACKEND / "online" / "cloudflared.exe"
SOURCE = "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-windows-amd64.exe"
PORT = 8000
LINK = re.compile(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com")
WINDOWS = os.name == "nt"


class Stop(Exception):
    """A plain message for the person at the computer."""


def port_busy() -> bool:
    with socket.socket() as s:
        s.settimeout(1)
        return s.connect_ex(("127.0.0.1", PORT)) == 0


def build_site() -> None:
    npm = shutil.which("npm")
    if not npm:
        raise Stop("Node.js was not found. Run setup_windows.bat first.")
    print("[1 of 4] Preparing the website. This takes about a minute...")
    if subprocess.run([npm, "exec", "--", "vite", "build"], cwd=ROOT / "frontend", capture_output=True).returncode or not (SITE / "index.html").exists():
        raise Stop("The website could not be prepared. Run setup_windows.bat once, then try again.")


def get_tool() -> str:
    found = shutil.which("cloudflared") or (str(TOOL) if TOOL.exists() else None)
    if found:
        print("[2 of 4] The link tool is ready.")
        return found
    if not WINDOWS:
        raise Stop("Install cloudflared first: https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/downloads/")
    print("[2 of 4] Downloading Cloudflare's free link tool, about 56 MB. Only once...")
    TOOL.parent.mkdir(exist_ok=True)
    part = TOOL.with_suffix(".part")
    try:
        with urllib.request.urlopen(SOURCE, timeout=60) as r, part.open("wb") as f:
            shutil.copyfileobj(r, f, 1 << 20)
            size = int(r.headers.get("Content-Length") or 0)
        if part.stat().st_size != size or part.read_bytes()[:2] != b"MZ":
            raise OSError("incomplete")
    except OSError as exc:
        part.unlink(missing_ok=True)
        raise Stop("The download did not work. Check the internet and try again.") from exc
    part.replace(TOOL)
    return str(TOOL)


def open_tunnel(tool: str) -> tuple[subprocess.Popen, str]:
    print("[3 of 4] Asking Cloudflare for a public link...")
    p = subprocess.Popen([tool, "tunnel", "--no-autoupdate", "--url", f"http://127.0.0.1:{PORT}"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8", errors="replace")
    found: list[str] = []
    lines: list[str] = []

    def read() -> None:  # keeps reading for as long as the link lives, so the tool never blocks
        for line in p.stdout or []:
            lines.append(line)
            del lines[:-30]
            if not found and (m := LINK.search(line)):
                found.append(m.group(0))

    threading.Thread(target=read, daemon=True).start()
    for _ in range(120):
        if found:
            return p, found[0]
        if p.poll() is not None:
            break
        time.sleep(0.5)
    p.kill()
    raise Stop("Cloudflare did not give a link. Check the internet and try again in a few minutes.\n\n" + "".join(lines[-6:]))


def answers(url: str, seconds: int, *also: subprocess.Popen) -> bool:
    end = time.time() + seconds
    while time.time() < end and all(p.poll() is None for p in also):
        try:
            with urllib.request.urlopen(url + "/api/health", timeout=10) as r:
                if r.status == 200:
                    return True
        except OSError:
            pass
        time.sleep(2)
    return False


def main() -> int:
    print("""
  SHARE AZAD LEDGER AGENT ONLINE

  Anyone with the link can open every dashboard, read every case in the app and change it, without a password.
  Only go on if the app holds invented people only. If you typed in a real person, do not share it.
""")
    if "--yes" not in sys.argv and input("  Type Y and press Enter to go on: ").strip().lower() != "y":
        print("  Stopped. Nothing was shared.")
        return 0
    if not (BACKEND / ".env").exists():
        raise Stop("Run setup_windows.bat first.")
    if port_busy():
        raise Stop("The app is already open. Close its black windows, then start this file again.")
    build_site()
    tunnel, link = open_tunnel(get_tool())
    server = None
    try:
        print("[4 of 4] Starting the app...")
        env = {**os.environ, "SHARE_HOST": link.removeprefix("https://"), "SITE_DIR": str(SITE), "OPEN_DASHBOARDS": "true", "DEMO_MODE": "true"}
        server = subprocess.Popen([sys.executable, "-m", "uvicorn", "app.main:app", "--port", str(PORT), "--log-level", "warning"], cwd=BACKEND, env=env)
        if not answers(f"http://127.0.0.1:{PORT}", 120, server):
            raise Stop("The app did not start. Look at the message above.")
        time.sleep(5)  # a new address needs a moment before it is known everywhere
        works = answers(link, 60, server, tunnel)
        (ROOT / "MY_LINK.txt").write_text(link + "\n", encoding="utf-8")
        if WINDOWS:
            ctypes.windll.kernel32.SetThreadExecutionState(0x80000001)  # do not fall asleep while this window is open
            subprocess.run("clip", input=link, text=True, shell=True, check=False)
        print(f"""
  ============================================================
  YOUR LINK:   {link}
  ============================================================
  {"It works." if works else "It is not answering yet. Wait two minutes, then open it on your phone."}
  {"It is copied. Paste it with Ctrl+V. " if WINDOWS else ""}It is also in the file MY_LINK.txt

  Keep this window open and the computer on and online. When you close it, the link stops.
  Next time you get a new link, so send people the new one.
""")
        if WINDOWS and works:
            os.startfile(link)  # type: ignore[attr-defined]
        while server.poll() is None and tunnel.poll() is None:
            time.sleep(2)
        raise Stop("The link has stopped. Start this file again to get a new one.")
    finally:
        for p in (server, tunnel):
            if p and p.poll() is None:
                p.terminate()


if __name__ == "__main__":
    try:
        sys.exit(main())
    except Stop as exc:
        print(f"\n  {exc}")
        sys.exit(1)
    except (KeyboardInterrupt, EOFError):
        print("\n  Sharing has stopped.")
