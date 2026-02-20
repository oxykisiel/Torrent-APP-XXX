import re
import time
import pathlib
from typing import List, Dict, Optional
from urllib.parse import quote

import requests
import json
from bs4 import BeautifulSoup

from .base import BaseScraper

class Bt4gprxScraper(BaseScraper):
    name = "bt4gprx"

    UNIT_MULTIPLIERS = {
        'b': 1,
        'kb': 1024,
        'kib': 1024,
        'mb': 1024 ** 2,
        'mib': 1024 ** 2,
        'gb': 1024 ** 3,
        'gib': 1024 ** 3,
        'tb': 1024 ** 4,
        'tib': 1024 ** 4,
    }

    @staticmethod
    def _parse_size_to_bytes(size_str: Optional[str]) -> Optional[int]:
        if not size_str:
            return None
        s = str(size_str).strip()
        s = s.replace('\u00A0', '')
        s = s.replace(' ', '')
        s = s.replace(',', '.')
        m = re.search(r"([0-9]+(?:\.[0-9]+)?)\s*([KMGT]?i?B)?", s, re.IGNORECASE)
        if not m:
            digits = ''.join(ch for ch in s if ch.isdigit())
            try:
                return int(digits) if digits else None
            except Exception:
                return None
        val = float(m.group(1))
        unit = (m.group(2) or 'B').lower()
        mult = Bt4gprxScraper.UNIT_MULTIPLIERS.get(unit, 1)
        try:
            return int(val * mult)
        except Exception:
            return None

    def _human_size(self, size_bytes: Optional[int]) -> str:
        if size_bytes is None:
            return ''
        if size_bytes >= 1024 ** 3:
            return f"{size_bytes / (1024 ** 3):.2f} GiB"
        if size_bytes >= 1024 ** 2:
            return f"{size_bytes / (1024 ** 2):.2f} MiB"
        if size_bytes >= 1024:
            return f"{size_bytes / 1024:.2f} KiB"
        return f"{size_bytes} B"


    def _parse_row(self, el) -> Dict:
        magnet = None
        for a in el.find_all('a', href=True):
            href = a['href']
            if href.startswith('magnet:'):
                magnet = href
                break
        if not magnet:
            for tag in el.find_all(True):
                for attr in ('data-magnet', 'data-href', 'href'):
                    v = tag.get(attr)
                    if v and isinstance(v, str) and v.startswith('magnet:'):
                        magnet = v
                        break
                if magnet:
                    break

        # title: try common title selectors first, then heuristics
        title = ''
        title_selectors = [
            'a.torrent-title', 'a.title', 'h3.title', 'h2.title', 'a[href^="/torrent/"]',
            'a[href^="/t/"]', 'a[href^="/details/"]'
        ]
        for sel in title_selectors:
            node = el.select_one(sel)
            if node:
                txt = node.get_text(strip=True)
                if txt:
                    title = txt
                    break
        if not title:
            for a in el.find_all('a', href=True):
                txt = a.get_text(strip=True)
                if txt and len(txt) > 3 and not txt.lower().startswith('download'):
                    title = txt
                    break

        # seeds/leeches: try to read dedicated elements first, fallback to numeric scan
        seeds = 0
        leeches = 0
        def _extract_int(s: str) -> Optional[int]:
            if not s:
                return None
            m = re.search(r"(\d[\d,]*)", s)
            if not m:
                return None
            try:
                return int(m.group(1).replace(',', ''))
            except Exception:
                return None

        seed_node = el.find(class_=re.compile(r'seed', re.IGNORECASE))
        leech_node = el.find(class_=re.compile(r'leech|peer', re.IGNORECASE))
        if seed_node:
            val = _extract_int(seed_node.get_text(' ', strip=True))
            if val is not None:
                seeds = val
        if leech_node:
            val = _extract_int(leech_node.get_text(' ', strip=True))
            if val is not None:
                leeches = val

        if seeds == 0 and leeches == 0:
            numeric_vals = []
            for td in el.find_all(['td', 'span', 'div']):
                txt = td.get_text(' ', strip=True)
                num = _extract_int(txt)
                if num is not None:
                    numeric_vals.append(num)
            if len(numeric_vals) >= 2:
                seeds = numeric_vals[-2]
                leeches = numeric_vals[-1]
            elif len(numeric_vals) == 1:
                seeds = numeric_vals[0]

        # size: prefer dedicated size nodes or patterns
        size_str = ''
        size_bytes = None
        size_node = el.select_one('[class*="size"], .torrent-size, .size')
        if size_node:
            size_txt = size_node.get_text(' ', strip=True)
            msz = re.search(r"([0-9]+[\d\.,]*\s*(?:KiB|MiB|GiB|KB|MB|GB|TiB|TB))", size_txt, re.IGNORECASE)
            if msz:
                size_str = msz.group(1).strip()
                size_bytes = self._parse_size_to_bytes(size_str)
        if size_bytes is None:
            txt_blob = el.get_text(' ', strip=True)
            msz = re.search(r"([0-9]+[\d\.,]*\s*(?:KiB|MiB|GiB|KB|MB|GB|TiB|TB))", txt_blob, re.IGNORECASE)
            if msz:
                size_str = msz.group(1).strip()
                size_bytes = self._parse_size_to_bytes(size_str)

        # uploaded/added
        uploaded = None
        if 'txt_blob' not in locals():
            txt_blob = el.get_text(' ', strip=True)
        um = re.search(r"(?:Uploaded|Added)[:\s]*([^,;\)]+)", txt_blob, re.IGNORECASE)
        if um:
            uploaded = um.group(1).strip()

        return {
            'title': title,
            'magnet': magnet,
            'size': self._human_size(size_bytes) if size_bytes is not None else size_str,
            'size_bytes': size_bytes,
            'seeds': seeds,
            'leeches': leeches,
            'uploaded': uploaded,
        }

    def search(self, query: str) -> List[Dict]:
        session = requests.Session()
        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/114.0 Safari/537.36'
        }

        # try to load saved Playwright cookies / storage_state (one-time manual verification workflow)
        try:
            root = pathlib.Path(__file__).parents[2]
            cookie_file = root / 'data' / 'bt4gprx_cookies.json'

            # 1) prefer explicit cookies file (older helper)
            if cookie_file.exists():
                try:
                    with cookie_file.open('r', encoding='utf-8') as f:
                        cookies = json.load(f)
                    for c in cookies:
                        name = c.get('name')
                        value = c.get('value')
                        domain = c.get('domain') or 'bt4gprx.com'
                        path = c.get('path') or '/'
                        if name and value:
                            try:
                                session.cookies.set(name, value, domain=domain, path=path)
                            except Exception:
                                session.cookies.set(name, value)
                    # if we loaded cookies, add a debug dump
                    try:
                        _ = session.cookies.get_dict()
                    except Exception:
                        pass
                except Exception:
                    pass

            # 2) also accept Playwright storage_state (newer helper); copy its cookies into requests.Session
            try:
                state_file = root / 'data' / 'bt4gprx_state.json'
                if state_file.exists():
                    try:
                        with state_file.open('r', encoding='utf-8') as f:
                            st = json.load(f)
                        if isinstance(st, dict):
                            for c in st.get('cookies', []):
                                name = c.get('name')
                                value = c.get('value')
                                domain = c.get('domain') or 'bt4gprx.com'
                                path = c.get('path') or '/'
                                if name and value:
                                    try:
                                        session.cookies.set(name, value, domain=domain, path=path)
                                    except Exception:
                                        session.cookies.set(name, value)
                    except Exception:
                        pass
            except Exception:
                pass
        except Exception:
            pass

        results: List[Dict] = []
        seen = set()
        max_pages = 8
        last_html = None
        root = pathlib.Path(__file__).parents[2]
        out_dir = root / 'data'
        out_dir.mkdir(parents=True, exist_ok=True)

        def _safe_name(s: str) -> str:
            return re.sub(r'[^A-Za-z0-9_-]', '_', s)[:120]

        def _dump_debug(q: str, page: int, url: str, req_headers: dict, resp=None, tag=''):
            safe_q = _safe_name(q)
            fname = out_dir / f'bt4gprx_debug_{safe_q}_p{page}{("_"+tag) if tag else ""}.txt'
            try:
                with fname.open('w', encoding='utf-8') as f:
                    f.write(f'URL: {url}\n\n')
                    f.write('REQUEST HEADERS:\n')
                    f.write(json.dumps(dict(req_headers), indent=2, ensure_ascii=False))
                    f.write('\n\n')
                    if resp is not None:
                        try:
                            f.write(f'STATUS: {resp.status_code}\n')
                        except Exception:
                            pass
                        f.write('\nRESPONSE HEADERS:\n')
                        try:
                            f.write(json.dumps(dict(resp.headers), indent=2, ensure_ascii=False))
                        except Exception:
                            f.write(str(getattr(resp, 'headers', '')))
                        f.write('\n\nRESPONSE BODY:\n')
                        try:
                            f.write(resp.text[:200000])
                        except Exception:
                            try:
                                f.write(str(resp.content)[:200000])
                            except Exception:
                                f.write('<could not dump body>')
            except Exception:
                pass

        # try multiple URL templates to support both /search/{q}/{page}/ and /search?q={q}&page={}
        url_templates = [
            "https://bt4gprx.com/search/{q}/{p}/",
            "https://bt4gprx.com/search?q={q}&page={p}",
            "https://bt4gprx.com/search?q={q}&p={p}",
            # fallback: single-page search using query param
            "https://bt4gprx.com/search?q={q}",
        ]

        for page in range(1, max_pages + 1):
            page_items = []
            for tmpl in url_templates:
                if '{p}' in tmpl:
                    url = tmpl.format(q=quote(query), p=page)
                else:
                    # no page param in template
                    # only use it for first page
                    if page != 1:
                        continue
                    url = tmpl.format(q=quote(query))

                try:
                    resp = session.get(url, headers=headers, timeout=10)
                    # dump initial response for debugging
                    _dump_debug(query, page, url, headers, resp, tag='resp')
                    resp.raise_for_status()
                except Exception:
                    # try next template
                    continue

                # some mirrors/sites use a JS security check that sets a cookie and redirects
                text = resp.text or ''
                if 'Security Check' in text and 'cf_chl_out' in text:
                    # try to extract token and timestamp from inline JS
                    # dump security page for inspection
                    _dump_debug(query, page, url, headers, resp, tag='security')
                    m_token = re.search(r"var\s+token\s*=\s*\"([^\"]+)\"", text)
                    m_ts = re.search(r"var\s+timestamp\s*=\s*\"([^\"]+)\"", text)
                    m_loc = re.search(r"window.location.href\s*=\s*\"([^\"]+)\"", text)
                    if m_token and m_ts:
                        cookie_value = f"{m_token.group(1)}|{m_ts.group(1)}"
                        # set cookie for domain
                        try:
                            session.cookies.set('cf_chl_out', cookie_value, domain='bt4gprx.com', path='/')
                        except Exception:
                            session.cookies.set('cf_chl_out', cookie_value)
                        # follow redirect URL if present
                        if m_loc:
                            redirect = m_loc.group(1)
                            if redirect.startswith('/'):
                                redirect_url = f"https://bt4gprx.com{redirect}"
                            else:
                                redirect_url = redirect
                        else:
                            redirect_url = url
                        try:
                            time.sleep(0.15)
                            resp = session.get(redirect_url, headers=headers, timeout=10)
                            _dump_debug(query, page, redirect_url, headers, resp, tag='redirect')
                            resp.raise_for_status()
                        except Exception:
                            # give up on this template
                            continue

                soup = BeautifulSoup(resp.text, 'html.parser')

                # prefer container with class 'torrent-item' else rows with magnet links
                items = soup.select('.torrent-item')
                if not items:
                    rows = soup.find_all('tr')
                    items = [r for r in rows if r.find('a', href=lambda h: h and h.startswith('magnet:'))]

                if not items:
                    # no results on this template, try next template
                    last_html = resp.text
                    # dump last HTML for this template
                    _dump_debug(query, page, url, headers, resp, tag='no_items')
                    continue

                # parse items
                for it in items:
                    parsed = self._parse_row(it)
                    mag = parsed.get('magnet')
                    if mag and mag in seen:
                        continue
                    if mag:
                        seen.add(mag)
                    if parsed.get('title') or parsed.get('magnet'):
                        page_items.append(parsed)

                # if we got items from a template, no need to try other templates for same page
                if page_items:
                    break

            if not page_items:
                # nothing found for this page across templates -> assume no more pages
                break

            # append unique page items
            results.extend(page_items)
            # polite delay
            time.sleep(0.25)

        # if we found nothing, dump last fetched HTML to workspace for inspection
        if not results and last_html:
            try:
                root = pathlib.Path(__file__).parents[2]
                out_dir = root / 'data'
                out_dir.mkdir(parents=True, exist_ok=True)
                safe_q = re.sub(r'[^A-Za-z0-9_-]', '_', query)[:120]
                out_path = out_dir / f'bt4gprx_{safe_q}.html'
                out_path.write_text(last_html, encoding='utf-8')
            except Exception:
                pass

        # If still empty, attempt Playwright rendering (optional dependency)
        if not results:
            try:
                try:
                    from playwright.sync_api import sync_playwright
                except Exception:
                    sync_playwright = None

                if sync_playwright:
                    try:
                        with sync_playwright() as pw:
                            # attempt headless first, then headful with simple stealth
                            attempts = [dict(headless=True), dict(headless=False)]
                            # try to use saved Playwright storage_state if present
                            ua = headers.get('User-Agent')
                            root = pathlib.Path(__file__).parents[2]
                            state_file = root / 'data' / 'bt4gprx_state.json'

                            for opt in attempts:
                                try:
                                    browser = pw.chromium.launch(**opt)
                                except Exception:
                                    continue

                                # create a realistic context; prefer storage_state when available
                                try:
                                    if state_file.exists():
                                        context = browser.new_context(storage_state=str(state_file), user_agent=ua, viewport={'width':1280, 'height':800})
                                    else:
                                        context = browser.new_context(user_agent=ua, viewport={'width':1280, 'height':800})
                                    page = context.new_page()
                                except Exception:
                                    try:
                                        page = browser.new_page()
                                    except Exception:
                                        try:
                                            browser.close()
                                        except Exception:
                                            pass
                                        continue

                                # basic stealth: override some navigator properties before any script runs
                                stealth_js = r"""
                                Object.defineProperty(navigator, 'webdriver', {get: () => undefined});
                                window.navigator.chrome = { runtime: {} };
                                Object.defineProperty(navigator, 'languages', {get: () => ['en-US', 'en']});
                                Object.defineProperty(navigator, 'plugins', {get: () => [1,2,3,4,5]});
                                """
                                try:
                                    page.add_init_script(stealth_js)
                                except Exception:
                                    pass

                                # try a few page URLs (first pages only)
                                for p in range(1, min(4, max_pages) + 1):
                                    test_url = f"https://bt4gprx.com/search/{quote(query)}/{p}/"
                                    try:
                                        page.goto(test_url, wait_until='networkidle', timeout=30000)
                                    except Exception:
                                        # fallback to domcontentloaded then small wait
                                        try:
                                            page.goto(test_url, wait_until='domcontentloaded', timeout=30000)
                                        except Exception:
                                            continue
                                        time.sleep(1.0)

                                    html = page.content()
                                    # detect Cloudflare / Turnstile challenge
                                    challenge_present = False
                                    try:
                                        if 'Security Check' in html or 'Performing security verification' in html or 'Just a moment' in html:
                                            challenge_present = True
                                    except Exception:
                                        pass

                                    # If challenge detected and we're running headful, prompt user to solve it
                                    if challenge_present and opt.get('headless') is False:
                                        print(f"[bt4gprx] Cloudflare challenge detected for '{query}' on {test_url} — a browser window was opened. Please complete verification in the browser.")
                                        print("After completing the verification, press Enter here or wait for the cookie to be set (timeout 120s).")
                                        # wait for cookie 'cf_chl_out' or user input
                                        got_cookie = False
                                        timeout = 120
                                        start = time.time()
                                        while time.time() - start < timeout and not got_cookie:
                                            try:
                                                ck = context.cookies()
                                                for c in ck:
                                                    if c.get('name') == 'cf_chl_out':
                                                        got_cookie = True
                                                        break
                                            except Exception:
                                                pass
                                            # non-blocking check if user pressed Enter
                                            try:
                                                import msvcrt
                                                if msvcrt.kbhit():
                                                    ch = msvcrt.getwch()
                                                    got_cookie = True
                                                    break
                                            except Exception:
                                                # fallback: no msvcrt available — do a sleep loop
                                                pass
                                            time.sleep(1.0)
                                        if not got_cookie:
                                            print('[bt4gprx] Challenge not solved within timeout, continuing.')
                                        else:
                                            print('[bt4gprx] Challenge appears solved — continuing.')
                                        # re-read page after verification
                                        try:
                                            html = page.content()
                                        except Exception:
                                            pass
                                    # save rendered HTML for inspection
                                    try:
                                        safe_q = _safe_name(query)
                                        render_path = out_dir / f'bt4gprx_render_{safe_q}_p{p}.html'
                                        render_path.write_text(html, encoding='utf-8')
                                    except Exception:
                                        pass

                                    # dump Playwright debug info (user agent, cookies)
                                    try:
                                        ua_val = page.evaluate('() => navigator.userAgent')
                                    except Exception:
                                        ua_val = None
                                    try:
                                        cookies = context.cookies()
                                    except Exception:
                                        cookies = None

                                    # Save Playwright cookies/state for future requests-based runs (if we got any)
                                    try:
                                        if cookies:
                                            # filter and write cookies intended for bt4gprx domain
                                            try:
                                                ck_filtered = [c for c in cookies if 'bt4gprx' in (c.get('domain') or '') or c.get('name') in ('cf_chl_out', 'cf_turnstile', 'cfTurnstile')]
                                                if ck_filtered:
                                                    cookie_file = root / 'data' / 'bt4gprx_cookies.json'
                                                    cookie_file.write_text(json.dumps(ck_filtered, ensure_ascii=False, indent=2), encoding='utf-8')
                                            except Exception:
                                                pass
                                            # update storage_state as well
                                            try:
                                                if state_file is not None:
                                                    context.storage_state(path=str(state_file))
                                            except Exception:
                                                pass
                                    except Exception:
                                        pass

                                    try:
                                        dbg_headers = {'playwright': True, 'user_agent': ua_val, 'url': page.url, 'cookies': cookies}
                                        _dump_debug(query, p, page.url, dbg_headers, resp=None, tag='playwright')
                                    except Exception:
                                        pass

                                    # parse items
                                    soup = BeautifulSoup(html, 'html.parser')
                                    items = soup.select('.torrent-item')
                                    if not items:
                                        rows = soup.find_all('tr')
                                        items = [r for r in rows if r.find('a', href=lambda h: h and h.startswith('magnet:'))]
                                    page_found = False
                                    for it in items:
                                        parsed = self._parse_row(it)
                                        mag = parsed.get('magnet')
                                        if mag and mag in seen:
                                            continue
                                        if mag:
                                            seen.add(mag)
                                        if parsed.get('title') or parsed.get('magnet'):
                                            results.append(parsed)
                                            page_found = True
                                    if page_found:
                                        break

                                try:
                                    context.close()
                                except Exception:
                                    pass
                                try:
                                    browser.close()
                                except Exception:
                                    pass

                                if results:
                                    break
                    except KeyboardInterrupt:
                        # Playwright was interrupted; return collected results so search doesn't crash
                        return results
                    except Exception:
                        # ignore Playwright/runtime errors and continue
                        pass
            except Exception:
                # Playwright not installed or failed — ignore
                pass

        return results
