"""Fetch a job description from a URL, safely.

The server fetches a URL a visitor typed, so this guards against server-side
request forgery (SSRF): only http(s) on ports 80/443, every hostname must
resolve to public addresses only (re-checked on each redirect), and the
response is capped in time and size. Pages that need JavaScript or a login
(LinkedIn, for example) won't work; the UI offers paste-the-text instead.

Known limit: the address is checked, then connected to separately, so a DNS
record that changes in between (DNS rebinding) could slip past. The feature
sits behind an access code, and the container can't reach the host's
private services anyway.
"""

from __future__ import annotations

import ipaddress
import json
import re
import socket
from html.parser import HTMLParser
from urllib.parse import urljoin, urlsplit

import httpx

MAX_BYTES = 3 * 1024 * 1024
MAX_REDIRECTS = 4
USER_AGENT = "Mozilla/5.0 (compatible; TalentMatch/1.0; resume tailoring)"
MIN_TEXT = 200


class FetchError(ValueError):
    """A problem fetching the URL, safe to show to the user."""


# ------------------------------------------------------------------ safety
def check_url(url: str) -> str:
    """Return the URL if it's safe to fetch, else raise FetchError."""
    url = url.strip()
    parts = urlsplit(url)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise FetchError("Enter a full web address starting with https://")
    if parts.username or parts.password:
        raise FetchError("Links with a username or password aren't supported.")
    if parts.port not in (None, 80, 443):
        raise FetchError("Only standard web ports are supported.")
    host = parts.hostname
    try:
        infos = socket.getaddrinfo(host, parts.port or (443 if parts.scheme == "https" else 80),
                                   type=socket.SOCK_STREAM)
    except socket.gaierror as e:
        raise FetchError(f"Couldn't find the website {host}.") from e
    for info in infos:
        address = ipaddress.ip_address(info[4][0])
        if not address.is_global or address.is_multicast:
            raise FetchError("That address isn't a public website.")
    return url


def fetch(url: str, timeout: float = 10.0) -> tuple[bytes, str, str]:
    """GET a public URL, following redirects safely. Returns (body, content type, final URL)."""
    with httpx.Client(timeout=timeout, follow_redirects=False,
                      headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/pdf,text/plain;q=0.9"}) as client:
        for _ in range(MAX_REDIRECTS + 1):
            check_url(url)
            try:
                with client.stream("GET", url) as response:
                    if response.is_redirect:
                        url = urljoin(url, response.headers.get("location", ""))
                        continue
                    if response.status_code in (401, 403):
                        raise FetchError("That page needs a login or blocks automated access. Paste the text instead.")
                    if response.status_code >= 400:
                        raise FetchError(f"The page returned an error ({response.status_code}).")
                    body = bytearray()
                    for chunk in response.iter_bytes():
                        body += chunk
                        if len(body) > MAX_BYTES:
                            raise FetchError("That page is too large.")
                    ctype = response.headers.get("content-type", "").split(";")[0].strip().lower()
                    return bytes(body), ctype, url
            except httpx.TimeoutException as e:
                raise FetchError("The page took too long to respond.") from e
            except httpx.HTTPError as e:
                raise FetchError("Couldn't load that page.") from e
    raise FetchError("That link redirects too many times.")


# --------------------------------------------------------------- HTML text
_SKIP = {"script", "style", "noscript", "svg", "nav", "footer", "header", "form", "button", "iframe", "template"}
_BLOCK = {"p", "div", "br", "li", "ul", "ol", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "section", "article", "main"}


class _PageParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.skip = 0
        self.chunks: list[str] = []
        self.title = ""
        self.og_title = ""
        self._in_title = False
        self._ld = False
        self.ld_json: list[str] = []

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "script" and (a.get("type") or "").lower() == "application/ld+json":
            self._ld = True
            self.ld_json.append("")
        if tag in _SKIP:
            self.skip += 1
        if tag == "title":
            self._in_title = True
        if tag == "meta" and a.get("property") == "og:title":
            self.og_title = a.get("content") or ""
        if tag in _BLOCK:
            self.chunks.append("\n")
        if tag == "li" and not self.skip:
            self.chunks.append("• ")

    def handle_endtag(self, tag):
        if tag in _SKIP and self.skip:
            self.skip -= 1
        if tag == "script":
            self._ld = False
        if tag == "title":
            self._in_title = False
        if tag in _BLOCK:
            self.chunks.append("\n")

    def handle_data(self, data):
        if self._ld:
            self.ld_json[-1] += data
        elif self._in_title:
            self.title += data
        elif not self.skip:
            self.chunks.append(data)


def _clean(text: str) -> str:
    lines = [re.sub(r"[ \t ]+", " ", line).strip() for line in text.splitlines()]
    out: list[str] = []
    for line in lines:
        if line or (out and out[-1]):
            out.append(line)
    return "\n".join(out).strip()


def _html_fragment_text(fragment: str) -> str:
    parser = _PageParser()
    parser.feed(fragment)
    return _clean("".join(parser.chunks))


def _job_postings(node):
    """Yield schema.org JobPosting objects anywhere in a JSON-LD document."""
    if isinstance(node, list):
        for item in node:
            yield from _job_postings(item)
    elif isinstance(node, dict):
        kind = node.get("@type")
        if kind == "JobPosting" or (isinstance(kind, list) and "JobPosting" in kind):
            yield node
        for key in ("@graph", "mainEntity", "itemListElement"):
            if key in node:
                yield from _job_postings(node[key])


def html_to_job_text(html: str) -> tuple[str, str]:
    """(title, text). Prefers the structured JobPosting many career sites embed."""
    parser = _PageParser()
    parser.feed(html)
    for raw in parser.ld_json:
        try:
            data = json.loads(raw)
        except ValueError:
            continue
        for posting in _job_postings(data):
            description = _html_fragment_text(str(posting.get("description") or ""))
            if len(description) >= MIN_TEXT:
                title = str(posting.get("title") or "").strip()
                org = posting.get("hiringOrganization")
                company = org.get("name") if isinstance(org, dict) else None
                header = [f"Job Title: {title}" if title else "", f"Company: {company}" if company else ""]
                return title, _clean("\n".join([*header, "", description]))
    title = (parser.og_title or parser.title).strip()
    return title, _clean("".join(parser.chunks))


def fetch_job(url: str, timeout: float = 10.0) -> dict:
    """Fetch a job posting. Returns {"name", "text"} or {"name", "pdf": bytes}."""
    body, ctype, final_url = fetch(check_url(url), timeout)
    host = urlsplit(final_url).hostname or "link"
    if ctype == "application/pdf" or body.startswith(b"%PDF-"):
        return {"name": f"{host} (PDF)", "pdf": body}
    if ctype in ("text/html", "application/xhtml+xml", "") or body.lstrip()[:15].lower().startswith((b"<!doctype", b"<html")):
        title, text = html_to_job_text(body.decode("utf-8", errors="replace"))
    elif ctype.startswith("text/"):
        title, text = "", _clean(body.decode("utf-8", errors="replace"))
    else:
        raise FetchError("That link isn't a web page, PDF or text file.")
    if len(text) < MIN_TEXT:
        raise FetchError(
            "Couldn't find a job description on that page. It may need JavaScript or a login. "
            "Paste the text instead."
        )
    return {"name": (title or host)[:120], "text": text}
