# -*- coding: utf-8 -*-
"""PUFF Sippii stock alert for an Android phone (Termux), on home internet.
Light: checks only the colours below, one page at a time, every 8 min (9 AM-4 PM Riyadh) or 18 min otherwise.
Usage:  python puff_phone.py YOUR_NTFY_TOPIC"""
import json, os, re, sys, gzip, time, urllib.request

DAY_MIN = 8         # minutes between rounds, 9 AM to 4 PM Riyadh time
NIGHT_MIN = 18      # minutes between rounds, the rest of the day
GAP_SEC = 4         # seconds between pages
LOW = 10            # alert when a size drops to this many or fewer
# Alert when a size drops to this many or fewer, by words in the product link. Others use LOW.
LOW_BY = {"chameleon": 100}
SLUGS = [
    "chameleon-sippii-bottle-baby-pink-conf-617366",
    "chameleon-sippii-bottle-berry-jam-conf-617367",
    "chameleon-sippii-bottle-burgundy-conf-617368",
    "chameleon-sippii-bottle-taupe-conf-617371",
    "puff-sippii-chameleon-mykonos-blue-350ml-i-00000230469-1",
    "puff-sippii-chameleon-mykonos-blue-450ml-i-00000230470-1",
    "puff-sippii-chameleon-mykonos-blue-550ml-i-00000230471-1",
    "puff-sippii-chocolate-brown-350-ml-chrome-i-00000194241-1",
    "puff-sippii-rose-gold-350-ml-chrome-i-00000194243-1",
    "puff-sippii-pink-350-ml-chrome-i-00000194240-1",
    "puff-sippii-african-violet-350-ml-matte-i-00000171480-1",
    "puff-sippii-butter-350-ml-matte-i-00000171454-1",
    "puff-sippii-purple-350-ml-matte-i-00000171482-1",
    "puff-sippii-burgandy-350-ml-matte-i-00000171486-1",
    "puff-sippii-burgandy-350-ml-rubber-i-00000171488-1",
    "puff-sippii-baby-blue-350-ml-matte-i-00000171468-1",
    "puff-sippii-baby-pink-350-ml-matte-i-00000171470-1",
    "puff-sippii-baby-pink-350-ml-shine-i-00000171472-1",
    "puff-sippii-eggplant-350-ml-matte-i-00000171484-1",
    "puff-sippii-chocolate-brown-350-ml-matte-i-00000171442-1",
    "puff-sippii-tiffany-350-ml-matte-i-00000171462-1",
    "puff-sippii-dessert-sage-350-ml-matte-i-00000171446-1",
    "puff-sippii-mykanos-blue-350-ml-matte-i-00000171464-1",
    "puff-sippii-mykanos-blue-350-ml-rubber-i-00000171466-1"
]

TOPIC = (sys.argv[1] if len(sys.argv) > 1 else os.environ.get("NTFY_TOPIC", "")).strip()
STATE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "puff_phone_state.json")
UA = "puff-stock-checker/1.0 (personal restock alert)"
NEXT_RE = re.compile(r'<script id="__NEXT_DATA__"[^>]*>(.*?)</script>', re.S)


class Blocked(Exception):
    pass


class NoNet(Exception):
    pass


class OddPage(Exception):
    """The site answered, but the page didn't have the usual product data (site glitch or new layout)."""
    pass


import socket
_real_gai = socket.getaddrinfo
_TG_HOST = "api.telegram.org"
_tg_ip = []


def _doh(name):
    """Look up a name over HTTPS (used only if the phone's normal lookup fails)."""
    for url in ("https://dns.google/resolve?name=%s&type=A" % name,
                "https://cloudflare-dns.com/dns-query?name=%s&type=A" % name):
        try:
            req = urllib.request.Request(url, headers={"Accept": "application/dns-json"})
            ans = json.load(urllib.request.urlopen(req, timeout=20)).get("Answer") or []
            ips = [a["data"] for a in ans if a.get("type") == 1]
            if ips:
                return ips
        except Exception as e:
            print("lookup via", url.split("/")[2], "failed:", e)
    return ["149.154.167.220"]   # Telegram's long-standing API address, last resort


def _gai(host, *a, **k):
    try:
        return _real_gai(host, *a, **k)
    except socket.gaierror:
        if host != _TG_HOST:
            raise
        if not _tg_ip:
            _tg_ip.extend(_doh(host))
            print("telegram: using address", _tg_ip[0])
        return _real_gai(_tg_ip[0], *a, **k)   # TLS still checks the real api.telegram.org certificate


socket.getaddrinfo = _gai

TG_FILE = os.path.expanduser("~/.puff_tg")   # line 1: bot token, line 2: chat id (filled in automatically)


def tg_conf():
    try:
        lines = [l.strip() for l in open(TG_FILE) if l.strip()]
    except Exception:
        return "", ""
    token = lines[0] if lines else ""
    chat = lines[1] if len(lines) > 1 else ""
    if token and not chat:   # find the chat id from the last message sent to the bot
        try:
            r = json.load(urllib.request.urlopen("https://api.telegram.org/bot%s/getUpdates" % token, timeout=30))
            for u in reversed(r.get("result", [])):
                m = u.get("message") or u.get("channel_post") or {}
                if m.get("chat", {}).get("id"):
                    chat = str(m["chat"]["id"])
                    open(TG_FILE, "w").write(token + "\n" + chat + "\n")
                    break
        except Exception as e:
            print("telegram setup failed:", e)
        if not chat:
            print("telegram: send any message to your bot, then run again")
    return token, chat


TG_TOKEN, TG_CHAT = tg_conf()
print("telegram:", "on" if TG_TOKEN and TG_CHAT else "off")


def telegram(msg, click=None):
    if not (TG_TOKEN and TG_CHAT):
        return
    text = msg + ("\n" + click if click and click not in msg else "")
    for _ in range(3):
        try:
            urllib.request.urlopen(urllib.request.Request(
                "https://api.telegram.org/bot%s/sendMessage" % TG_TOKEN,
                json.dumps({"chat_id": TG_CHAT, "text": text, "disable_web_page_preview": True}).encode(),
                {"Content-Type": "application/json"}), timeout=30).read()
            print("telegram sent")
            return
        except Exception as e:
            print("telegram failed:", e)
            time.sleep(5)


def ntfy(msg, title="PUFF", click=None, prio=4):
    telegram(msg, click)
    body = {"topic": TOPIC, "title": title, "message": msg, "priority": prio}
    if click:
        body["click"] = click
    for _ in range(3):
        try:
            urllib.request.urlopen(urllib.request.Request("https://ntfy.sh/", json.dumps(body).encode(),
                                   {"Content-Type": "application/json"}), timeout=30).read()
            print("ntfy sent:", title)
            return
        except Exception as e:
            print("ntfy failed:", e)
            time.sleep(5)


def mlv(v):
    d = re.sub(r"\D", "", str(v))
    return 1000 if str(v).upper().startswith("1L") else (int(d) if d else 0)


PARENT = {}   # size page slug -> colour page slug (the colour page lists all sizes)


def product(slug, depth=0):
    slug = PARENT.get(slug, slug)
    url = "https://www.boutiqaat.com/ar-sa/women/%s/p/" % slug
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept-Language": "ar,en;q=0.8",
                                               "Accept-Encoding": "gzip"})
    for attempt in range(2):
        try:
            with urllib.request.urlopen(req, timeout=60) as r:
                raw = r.read()
                if r.headers.get("Content-Encoding", "").lower() == "gzip":
                    raw = gzip.decompress(raw)
                final_url, status = r.geturl(), r.status
            break
        except urllib.error.HTTPError as e:
            if e.code in (403, 429):
                raise Blocked(e.code)
            if attempt:
                raise
            time.sleep(10)
        except (urllib.error.URLError, OSError) as e:   # no answer at all: phone offline / DNS
            raise NoNet(e)
    html = raw.decode("utf-8", "replace")
    t = re.search(r"<title[^>]*>(.*?)</title>", html, re.S)
    info = "HTTP %s, %d bytes, title=%r" % (status, len(raw), (t.group(1).strip()[:60] if t else ""))
    if final_url.rstrip("/") != url.rstrip("/"):
        info += ", went to " + final_url[:90]
    m = NEXT_RE.search(html)
    if not m:
        raise OddPage("no page data (" + info + ")")
    nd = json.loads(m.group(1))
    pp = (nd.get("props") or {}).get("pageProps") or {}
    if "response" not in pp:
        raise OddPage("no 'response' (page=%s, pageProps keys=%s, %s)" % (nd.get("page"), ",".join(list(pp)[:10]) or "none", info))
    r = pp["response"]
    r = r[0] if isinstance(r, list) else r
    name = r.get("name") or slug
    out = {}
    for o in r.get("multi_configurable_option") or []:
        ch = o.get("single_child_info") or {}
        u = "https://www.boutiqaat.com/ar-sa/women/" + re.sub(r"/p/?$", "", ch.get("slug") or slug) + "/p/"
        out[u] = {"name": name, "ml": mlv(o.get("value")), "qty": int(float(o.get("available_qty") or 0)),
                  "price": int(float(ch.get("final_price_with_tax") or 0)), "url": u}
    parent = re.sub(r"^/|/p/?$", "", str(r.get("parentSlug") or "")).split("/")[-1]
    if not out and parent and parent != slug and depth == 0:
        time.sleep(GAP_SEC)
        res = product(parent, 1)
        PARENT[slug] = parent
        return res
    if not out:   # a single-size page with no colour page: read its own stock if it shows one
        for k in ("available_qty", "qty_available", "qty", "stock_qty", "quantity"):
            if r.get(k) not in (None, ""):
                m2 = re.search(r"(\d{3,4})\s*-?\s*ml", slug)
                out[url] = {"name": name, "ml": int(m2.group(1)) if m2 else mlv(r.get("size") or 0),
                            "qty": int(float(r.get(k) or 0)),
                            "price": int(float(r.get("final_price_with_tax") or r.get("price") or 0)), "url": url}
                break
    if not out:
        raise ValueError("no sizes on page (parent=%s, keys: %s)" % (parent, ",".join(k for k in r if re.search("opt|qty|child|config|size", k, re.I)) or len(r)))
    return out


def wait_min():
    h = time.gmtime(time.time() + 3 * 3600).tm_hour   # Riyadh = UTC+3
    return DAY_MIN if 9 <= h < 16 else NIGHT_MIN


def line(it):
    return "%s\nالحجم: %s مل\nالسعر: %s ر.س\nالكمية المتوفرة: %s حبة" % (it["name"], it["ml"], it["price"], it["qty"])


def main():
    if not TOPIC:
        sys.exit("اكتب اسم قناة ntfy بعد الأمر، مثال: python puff_phone.py puff-123")
    try:
        state = json.load(open(STATE))
    except Exception:
        state = {}
    first = not state
    bad_rounds = 0
    while True:
        live, offline, odd = {}, False, 0
        try:
            done = set()
            for s in SLUGS:
                if PARENT.get(s) in done:   # its colour page was already read this round
                    continue
                try:
                    got = product(s)
                    done.add(PARENT.get(s, s))
                    for it in got.values():
                        it["limit"] = next((n for w, n in LOW_BY.items() if w in s), LOW)
                    live.update(got)
                    print("ok", len(got), "sizes:", s.replace("puff-sippii-", "")[:34])
                except Blocked:
                    raise
                except NoNet as e:
                    print("no internet:", e)
                    offline = True
                    break
                except OddPage as e:
                    odd += 1
                    if odd == 1:
                        print("odd page:", s[12:45], e)   # details once per round
                    else:
                        print("skip", s[12:45], "(same)")
                except Exception as e:
                    print("skip", s, e)
                time.sleep(GAP_SEC)
        except Blocked as e:
            print("blocked:", e)
            ntfy("⛔ بوتيكات رفض الفحص من جوالك (%s)، فوقفت المراقبة عشان ما ينحظر النت عندك.\nشغّلها مرة ثانية بعدين." % e)
            sys.exit(1)
        if offline and not live:
            print(time.strftime("%H:%M"), "no internet, trying again in 2 minutes")
            time.sleep(120)
            continue
        if not live:
            # The site answered but no page had product data: wait (15, 30, then 60 minutes) and try again.
            bad_rounds += 1
            wait = min(60, 15 * 2 ** (bad_rounds - 1))
            print(time.strftime("%H:%M"), "nothing read this round, trying again in %d minutes" % wait)
            if bad_rounds == 1:
                ntfy("⚠️ صفحات بوتيكات طلعت بشكل غير معتاد، فما قدرت أقرأ المخزون.\nما وقفت: بأجرب مرة ثانية بعد %d دقيقة وأخفف المحاولات، وأقول لك لما يرجع يشتغل." % wait)
            time.sleep(wait * 60)
            continue
        if bad_rounds:
            ntfy("✅ رجع الفحص يقرأ صفحات بوتيكات عادي.")
            bad_rounds = 0
        if first:
            out = sum(1 for i in live.values() if i["qty"] == 0)
            ntfy("👋 بدأت المراقبة من الجوال.\nأراقب %d حجم/لون، منها %d غير متوفر الآن.\nالفحص كل %d دقائق من 9 الصبح لين 4 العصر، وكل %d دقيقة باقي الوقت." % (len(live), out, DAY_MIN, NIGHT_MIN))
            first = False
        else:
            for u, it in live.items():
                old = state.get(u)
                if old is None:
                    continue
                if old == 0 and it["qty"] > 0:
                    ntfy("🟢 رجع متوفر!\n" + line(it), "🟢 رجع متوفر: %d حبة" % it["qty"], u, 5)
                elif old > it["limit"] and 0 < it["qty"] <= it["limit"]:
                    ntfy("🟠 قربت تخلص!\n" + line(it), "🟠 باقي %d حبة" % it["qty"], u, 4)
        low = sorted((it for it in live.values() if it["limit"] == LOW_BY["chameleon"] and 0 < it["qty"] <= it["limit"]),
                     key=lambda i: i["qty"])
        moved = any(state.get(u) != it["qty"] and (it["qty"] <= it["limit"] or (state.get(u) or 0) <= it["limit"])
                    for u, it in live.items() if it["limit"] == LOW_BY["chameleon"])
        if low and moved:   # only when a Chameleon size at 100 or fewer changed: send all of them with what is left
            ntfy("\n".join("%s %s مل: باقي %d حبة" % (i["name"], i["ml"], i["qty"]) for i in low), "🦎 كامليون تحت 100: %d حجم" % len(low), None, 3)
        state.update({u: it["qty"] for u, it in live.items()})
        json.dump(state, open(STATE, "w"))
        print(time.strftime("%H:%M"), "checked", len(live), "sizes")
        time.sleep(wait_min() * 60)


if __name__ == "__main__":
    main()
