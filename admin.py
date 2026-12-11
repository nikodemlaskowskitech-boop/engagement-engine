"""
The admin page (30 Nov 2026, the Ask box step 4c): demo logins, AI spend and briefs, on your
laptop only. It isn't published anywhere.

    python admin.py               sign in with `aws login --profile cairnpath` first

It reads where the admin API and its sign-in page are from the CairnpathAdmin stack's outputs
(addresses and an ID, nothing secret), serves the page at http://localhost:<[admin] page_port>/
and opens it in your browser. You sign in there (your admin login, then your authenticator
app). The page then talks to AWS directly; this script only serves its three files.

Safe by construction:
- it listens on 127.0.0.1 only, so nothing else on the network can reach it;
- it answers only when the address typed is localhost:<port> (the Host header), so a web page
  can't reach it by pointing a domain name at 127.0.0.1 (DNS rebinding);
- the page may call the admin API and the sign-in page, nothing else (its content policy),
  and runs only its own script file.
Ctrl+C stops it. Nothing is written to disk.
"""
import argparse
import http.server
import json
import sys
import webbrowser
from pathlib import Path
from urllib.parse import urlsplit

from settings import SETTINGS

HERE = Path(__file__).resolve().parent / "admin"
STACK = "CairnpathAdmin"
FILES = {"/": ("admin.html", "text/html; charset=utf-8"),
         "/admin.js": ("admin.js", "text/javascript; charset=utf-8"),
         "/admin.css": ("admin.css", "text/css; charset=utf-8")}


def stack_config(cfn):
    """The page's settings, from the admin stack's outputs."""
    stacks = cfn.describe_stacks(StackName=STACK)["Stacks"]
    out = {o["OutputKey"]: o["OutputValue"] for o in stacks[0].get("Outputs", [])}
    return {"api": out["AdminApiUrl"], "client_id": out["AdminClientId"],
            "login": out["AdminLoginUrl"].rstrip("/"), "redirect": out["AdminRedirect"]}


def origin(url):
    u = urlsplit(url)
    return f"{u.scheme}://{u.netloc}"


def csp(conf):
    return ("default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
            f"connect-src {origin(conf['api'])} {origin(conf['login'])}; "
            "base-uri 'none'; form-action 'none'; frame-ancestors 'none'")


def page(conf):
    """admin.html with the settings in it, as JSON a script can't break out of."""
    data = json.dumps(conf).replace("<", "\\u003c")
    return (HERE / "admin.html").read_text(encoding="utf-8").replace("__CONFIG__", data).encode("utf-8")


def make_server(conf, port):
    host_ok = {f"localhost:{port}"}
    # the friendly name (settings [admin] page_name, via the hosts file) only redirects: the sign-in
    # returns to localhost, and a session started under another name would lose its PKCE secret
    friendly = {f"{SETTINGS['admin']['page_name']}:{port}", SETTINGS["admin"]["page_name"]}

    class Page(http.server.BaseHTTPRequestHandler):
        def _send(self, code, body=b"", kind="text/plain; charset=utf-8"):
            self.send_response(code)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Security-Policy", csp(conf))
            self.send_header("X-Content-Type-Options", "nosniff")
            self.send_header("Referrer-Policy", "no-referrer")
            self.send_header("X-Frame-Options", "DENY")
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(body)

        def do_GET(self):
            if self.headers.get("Host") in friendly:
                self.send_response(302)
                self.send_header("Location", f"http://localhost:{port}/")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                return
            if self.headers.get("Host") not in host_ok:          # DNS rebinding: only the address we opened
                return self._send(403, b"Open http://localhost:%d/" % port)
            path = urlsplit(self.path).path
            if path not in FILES:
                return self._send(404, b"Not here.")
            name, kind = FILES[path]
            body = page(conf) if name == "admin.html" else (HERE / name).read_bytes()
            self._send(200, body, kind)

        def do_POST(self):
            self._send(405, b"This page only serves itself.")
        do_PUT = do_DELETE = do_PATCH = do_POST

        def log_message(self, *args):                            # quiet: the sign-in code rides in the address
            pass

    return http.server.ThreadingHTTPServer(("127.0.0.1", port), Page)


def main(argv=None):
    ap = argparse.ArgumentParser(description="The admin page, on this laptop only.")
    ap.add_argument("--no-browser", action="store_true", help="don't open the browser")
    ap.add_argument("--config", help="a JSON file with api, client_id, login, redirect (tests); default: the stack")
    ap.add_argument("--port", type=int, default=int(SETTINGS["admin"]["page_port"]),
                    help="tests only: the sign-in returns to [admin] page_port")
    a = ap.parse_args(argv)
    if a.config:
        conf = json.loads(Path(a.config).read_text(encoding="utf-8"))
    else:
        import boto3
        aws = SETTINGS["aws"]
        session = boto3.Session(profile_name=aws.get("profile") or None, region_name=aws["region"])
        try:
            conf = stack_config(session.client("cloudformation"))
        except Exception as e:
            sys.exit(f"Couldn't read the {STACK} stack ({type(e).__name__}). Signed in (aws login --profile cairnpath)? Deployed?")
    server = make_server(conf, a.port)
    url = f"http://localhost:{a.port}/"
    print(f"The admin page: {url}  (Ctrl+C to stop)")
    if not a.no_browser:
        webbrowser.open(url)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("Stopped.")


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    main()
