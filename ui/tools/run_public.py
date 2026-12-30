"""Put this computer's QR Cafe on the Internet for a demo, and show the QR code of every table.

One command does what instruction.md section 6 does in three windows: Cloudflare Quick Tunnel,
new QR codes for the tunnel address, web server (debug off) and background jobs.

    cd ui
    .\\.venv\\Scripts\\python.exe tools\\run_public.py              # public, needs cloudflared
    .\\.venv\\Scripts\\python.exe tools\\run_public.py --local      # this computer only, no tunnel

Anyone with the link can open the site, the staff login page included: use strong staff passwords.
Ctrl+C stops everything. The address changes at every run, so old QR pictures stop working.
"""
import argparse
import base64
import html
import json
import os
import re
import secrets
import shutil
import socket
import ssl
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

UI = Path(__file__).resolve().parent.parent
LOGS = UI / "logs"
QR_DIR = UI / "qr_codes" / "demo"   # qr_codes/ is not in Git
TUNNEL_SECONDS = 1800
TUNNEL_URL = re.compile(r"https://(?!api\.)[a-z0-9-]+\.trycloudflare\.com")
LIST_TABLES = ("from ordering.models import Table; "
               "[print('TABLE', t.table_number, t.qr_code_url) "
               "for t in Table.objects.exclude(status='Inactive').order_by('table_number')]")

PAGE = """<!DOCTYPE html><html lang="en"><head><meta charset="utf-8"><title>QR Cafe: table QR codes</title><style>
body{{font-family:system-ui,sans-serif;margin:24px;color:#3b2314;background:#faf6f2}}
main{{display:grid;grid-template-columns:repeat(auto-fill,minmax(210px,1fr));gap:16px}}
figure{{margin:0;padding:14px;background:#fff;border:1px solid #e3d5c8;border-radius:12px;text-align:center;break-inside:avoid}}
img{{width:100%;image-rendering:pixelated}} figcaption{{font-size:20px;font-weight:700}} a{{color:#7b4a2b}}
</style></head><body><h1>QR Cafe</h1><p>Scan the code of your table. Staff: <a href="{staff}">{staff}</a></p>
<main>{cards}</main></body></html>"""


def find_cloudflared() -> str:
    places = [shutil.which("cloudflared")]
    for folder in ("ProgramFiles(x86)", "ProgramFiles"):
        places.append(str(Path(os.environ.get(folder, "")) / "cloudflared" / "cloudflared.exe"))
    for place in places:
        if place and Path(place).is_file():
            return place
    raise SystemExit("cloudflared is not installed. Install it once, then open a new terminal:\n"
                     "    winget install --id Cloudflare.cloudflared")


def start(name: str, command: list[str], env: dict) -> tuple[subprocess.Popen, Path]:
    log = LOGS / f"public_{name}.log"
    with open(log, "w", encoding="utf-8") as out:
        process = subprocess.Popen(command, cwd=UI, env=env, stdout=out, stderr=subprocess.STDOUT)
    return process, log


def wait_for(what: str, process: subprocess.Popen, log: Path, check, seconds: int = 45):
    """Return the first true value of check(). Stop with the end of the log if it never comes."""
    end = time.time() + seconds
    while time.time() < end and process.poll() is None:
        value = check()
        if value:
            return value
        time.sleep(0.5)
    tail = "\n".join(log.read_text(encoding="utf-8", errors="replace").splitlines()[-12:])
    raise SystemExit(f"{what} did not start. End of {log}:\n{tail}")


def tunnel_address(log: Path) -> str | None:
    text = log.read_text(encoding="utf-8", errors="replace")
    found = TUNNEL_URL.search(text)
    # The address is printed before it works: wait until the tunnel is connected too.
    return found[0] if found and "Registered tunnel connection" in text else None


def reachable(host: str) -> bool:
    """Is the tunnel address open to the public?

    Ask Cloudflare's edge by IP, and Google's DNS service over HTTPS. Looking the name up on this
    computer too early would make its DNS remember "no such address".
    """
    try:
        context = ssl.create_default_context()
        with socket.create_connection(("trycloudflare.com", 443), timeout=5) as raw:
            with context.wrap_socket(raw, server_hostname=host) as edge:
                edge.sendall(f"GET /healthz/ HTTP/1.1\r\nHost: {host}\r\nConnection: close\r\n\r\n".encode())
                status = edge.recv(64).split(b" ")[1]
        if status == b"530":   # the edge does not know this tunnel (yet); 502 = it does, server not started
            return False
        with urllib.request.urlopen(f"https://dns.google/resolve?name={host}&type=A", timeout=5) as answer:
            return bool(json.load(answer).get("Answer"))
    except (OSError, IndexError, ValueError):
        return False


def open_tunnel(cloudflared: str, local_url: str, env: dict, running: dict) -> str:
    """Start a tunnel and return its address once the public can really open it.

    cloudflared says "registered" at once, but Cloudflare can need from 1 to over 10 minutes to switch the
    address on. A new tunnel would start that wait again, so keep this one.
    """
    command = [cloudflared, "tunnel", "--no-autoupdate", "--url", local_url]
    process, log = running["tunnel"] = start("tunnel", command, env)
    base_url = wait_for("The tunnel", process, log, lambda: tunnel_address(log))
    print(f"Address: {base_url}\nWaiting until Cloudflare switches it on (1 to 10 minutes, sometimes more). "
          "Do not open it yet.", flush=True)
    began, good = time.time(), 0
    while time.time() - began < TUNNEL_SECONDS and process.poll() is None:
        good = good + 1 if reachable(base_url.removeprefix("https://")) else 0
        if good == 5:   # it comes and goes at first: ask for several good answers in a row
            return base_url
        time.sleep(4)
        print(f"\r  {time.time() - began:.0f} s", end="", flush=True)
    raise SystemExit(f"\n{base_url} still does not open. Run this again, or try another network. Log: {log}")


def healthy(base_url: str) -> bool:
    try:
        request = urllib.request.Request(base_url + "/healthz/", headers={"User-Agent": "qrcafe-demo"})
        with urllib.request.urlopen(request, timeout=5) as response:
            return response.status == 200
    except OSError:
        return False


def manage(env: dict, *args: str) -> str:
    result = subprocess.run([sys.executable, "manage.py", *args], cwd=UI, env=env, capture_output=True,
                            text=True, encoding="utf-8", errors="replace")
    if result.returncode:
        raise SystemExit(f"manage.py {args[0]} failed:\n{(result.stdout + result.stderr)[-1500:]}")
    return result.stdout


def make_qr_page(env: dict, base_url: str) -> tuple[Path, list[tuple[str, str]]]:
    manage(env, "generate_qr", "--base-url", base_url, "--output-dir", str(QR_DIR))
    lines = manage(env, "shell", "-c", LIST_TABLES).splitlines()
    tables = [tuple(line.split()[1:3]) for line in lines if line.startswith("TABLE ")]
    if not tables:
        raise SystemExit("There are no tables yet. Run manage.py seed_demo first (instruction.md, section 2).")
    cards = ""
    for number, url in tables:
        picture = base64.b64encode((QR_DIR / f"table_{number}.png").read_bytes()).decode()
        cards += (f'<figure><img alt="QR code of table {html.escape(number)}" src="data:image/png;base64,{picture}">'
                  f'<figcaption><a href="{html.escape(url)}">Table {html.escape(number)}</a></figcaption></figure>')
    page = QR_DIR / "index.html"
    page.write_text(PAGE.format(staff=f"{base_url}/staff/login/", cards=cards), encoding="utf-8")
    return page, tables


def main() -> None:
    parser = argparse.ArgumentParser(description="Run QR Cafe for a demo and show every table's QR code.")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--local", action="store_true", help="no tunnel: only this computer can open the site")
    parser.add_argument("--no-browser", action="store_true", help="do not open the page with the QR codes")
    options = parser.parse_args()
    cloudflared = None if options.local else find_cloudflared()
    local_url = f"http://127.0.0.1:{options.port}"
    with socket.socket() as probe:
        if probe.connect_ex(("127.0.0.1", options.port)) == 0:
            raise SystemExit(f"Port {options.port} is in use. Stop the other server or add --port 8010.")

    LOGS.mkdir(exist_ok=True)
    env = os.environ | {
        "PYTHONIOENCODING": "utf-8", "PYTHONUNBUFFERED": "1",
        "DJANGO_DEBUG": "True" if options.local else "False",
        "DJANGO_SECRET_KEY": secrets.token_urlsafe(50),
        "DJANGO_ALLOWED_HOSTS": "127.0.0.1,localhost",
        # cloudflared passes a visitor's own X-Real-IP through: trusting it would let anyone avoid
        # the login lockout. Empty = trust nobody.
        "LOGIN_TRUSTED_PROXIES": "",
    }
    manage(env, "migrate", "--check")   # stops here if the database is not up to date

    running: dict[str, tuple[subprocess.Popen, Path]] = {}
    try:
        base_url = local_url
        if cloudflared:
            base_url = open_tunnel(cloudflared, local_url, env, running)
            env["DJANGO_ALLOWED_HOSTS"] += "," + base_url.removeprefix("https://")
            env["DJANGO_CSRF_TRUSTED_ORIGINS"] = base_url

        page, tables = make_qr_page(env, base_url)
        # --insecure: runserver also sends the CSS and JavaScript files while debug is off.
        running["server"] = start("server", [sys.executable, "manage.py", "runserver", f"127.0.0.1:{options.port}",
                                             "--noreload", "--insecure"], env)
        wait_for("The web server", *running["server"], lambda: healthy(local_url))
        running["jobs"] = start("jobs", [sys.executable, "manage.py", "run_jobs"], env)

        print(f"\nStaff login: {base_url}/staff/login/")
        for number, url in tables:
            print(f"Table {number}: {url}")
        print(f"\nAll QR codes on one page: {page}")
        if cloudflared:
            print("The site is PUBLIC: anyone with a link can open it.")
        print("Press Ctrl+C to stop.")
        if not options.no_browser:
            webbrowser.open(page.as_uri())

        while True:
            for name, (process, log) in running.items():
                if process.poll() is not None:
                    raise SystemExit(f"The {name} stopped by itself, so everything is being closed. See {log}")
            time.sleep(1)
    except KeyboardInterrupt:
        print("\nStopping...")
    finally:
        for process, _ in reversed(list(running.values())):
            if process.poll() is None:
                process.terminate()
        for process, _ in running.values():
            try:
                process.wait(timeout=10)
            except subprocess.TimeoutExpired:
                process.kill()


if __name__ == "__main__":
    main()
