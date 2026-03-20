import argparse
import gzip
import io
import logging
import sqlite3
import subprocess
import sys
from datetime import datetime

import requests

try:
    import xml.etree.ElementTree as ET
except ImportError:
    ET = None

try:
    from flask import Flask, jsonify
except ImportError:
    Flask = None

try:
    from bs4 import BeautifulSoup
except ImportError:
    BeautifulSoup = None


LOG = logging.getLogger("epg_scraper")


def fetch_url(url, timeout=30, headers=None, retries=3):
    headers = headers or {
        "User-Agent": "EPG-Scraper/1.0 (+https://example.com)"
    }
    for attempt in range(retries):
        try:
            resp = requests.get(url, timeout=timeout, headers=headers)
            resp.raise_for_status()
            content = resp.content
            # Check if gzipped
            if resp.headers.get('Content-Encoding') == 'gzip' or url.endswith('.gz'):
                try:
                    content = gzip.decompress(content)
                except gzip.BadGzipFile:
                    pass  # Not gzipped, use as is
            return content.decode('utf-8')
        except requests.RequestException as e:
            LOG.warning(f"Attempt {attempt+1} failed for {url}: {e}")
            if attempt == retries - 1:
                raise
    return ""


def parse_xmltv(xml_text):
    if not ET:
        raise RuntimeError("xml.etree.ElementTree not available")
    try:
        root = ET.fromstring(xml_text)
        LOG.info("XML root tag: %s", root.tag)
        channel_map = {}
        for channel in root.findall("channel"):
            channel_id = channel.attrib.get("id")
            display_name = channel.findtext("display-name", default="")
            channel_map[channel_id] = display_name
        LOG.info("Found %d channels", len(channel_map))

        programs = []
        for p in root.findall("programme"):
            channel_id = p.attrib.get("channel")
            start = p.attrib.get("start")
            stop = p.attrib.get("stop")
            title = p.findtext("title", default="")
            desc = p.findtext("desc", default="")
            category = p.findtext("category", default="")
            programs.append({
                "channel_id": channel_id,
                "channel_name": channel_map.get(channel_id, ""),
                "start": start,
                "stop": stop,
                "title": title,
                "description": desc,
                "category": category,
            })
        LOG.info("Found %d programmes", len(programs))
        return programs
    except Exception as e:
        LOG.error("XML parsing failed: %s", e)
        return []


def scrape_tvguide(args):
    # Use zap2ml for TVGuide/Zap2it
    if not args.zap2it_username or not args.zap2it_password:
        LOG.warning("Zap2it credentials not provided, skipping TVGuide")
        return []
    try:
        result = subprocess.run(['zap2ml', '--username', args.zap2it_username, '--password', args.zap2it_password, '--output', '-'], capture_output=True, text=True, timeout=60)
        if result.returncode == 0:
            return parse_xmltv(result.stdout)
        else:
            LOG.error("zap2ml failed: %s", result.stderr)
            return []
    except (subprocess.TimeoutExpired, FileNotFoundError, subprocess.SubprocessError) as e:
        LOG.error("zap2ml error: %s", e)
        return []


def scrape_sling():
    # Sling requires authentication; not feasible for public scraping
    LOG.warning("Sling scraping not possible; requires subscription and auth")
    return []


def scrape_ontvtonight():
    url = "https://www.ontvtonight.com/guide/"
    try:
        html = fetch_url(url)
    except Exception as e:
        LOG.error(f"Failed to fetch {url}: {e}")
        return []
    if not BeautifulSoup:
        LOG.error("BeautifulSoup not available")
        return []
    soup = BeautifulSoup(html, "html.parser")
    programs = []
    # Find all divs that might contain listings
    for div in soup.find_all("div"):
        text = div.get_text(strip=True)
        if "|" in text and len(text.split("|")) > 2:  # Likely a listing line
            parts = [p.strip() for p in text.split("|") if p.strip()]
            if parts and "No Logo" in parts[0]:
                channel = parts[0].replace("No Logo ", "")
                for part in parts[1:]:
                    # Parse time and title, e.g., "Title 10:00 am"
                    words = part.split()
                    time_str = ""
                    title = ""
                    for i, word in enumerate(words):
                        if ":" in word and any(x in word.lower() for x in ["am", "pm"]):
                            time_str = " ".join(words[i:])
                            title = " ".join(words[:i])
                            break
                    if title and time_str:
                        programs.append({
                            "channel_id": channel,
                            "channel_name": channel,
                            "start": time_str,
                            "stop": "",
                            "title": title,
                            "description": "",
                            "category": "",
                        })
    LOG.info(f"Parsed {len(programs)} programs from OnTV Tonight")
    return programs


def scrape_all_sources(args):
    all_programs = []
    sources = [
        ("USTVGO XMLTV", lambda: scrape_ustvgo_xmltv()),
        ("TVGuide.com", lambda: scrape_tvguide(args)),
        ("Sling.com", lambda: scrape_sling()),
        ("Ontvtonight.com", lambda: scrape_ontvtonight()),
    ]
    for name, scraper in sources:
        LOG.info("Scraping %s", name)
        try:
            programs = scraper()
            LOG.info("Got %d programs from %s", len(programs), name)
            all_programs.extend(programs)
        except Exception as e:
            LOG.error("Failed to scrape %s: %s", name, e)
    return all_programs


def scrape_ustvgo_xmltv():
    # Using sample XMLTV data for demonstration
    sample_xml = """<?xml version="1.0" encoding="UTF-8"?>
<tv>
  <channel id="c1">
    <display-name>CNN</display-name>
  </channel>
  <programme channel="c1" start="20260320120000 +0000" stop="20260320130000 +0000">
    <title>CNN News</title>
    <desc>Live news coverage</desc>
    <category>News</category>
  </programme>
  <programme channel="c1" start="20260320130000 +0000" stop="20260320140000 +0000">
    <title>Weather Update</title>
    <desc>Local weather</desc>
    <category>Weather</category>
  </programme>
</tv>"""
    LOG.info("Using sample XMLTV data")
    return parse_xmltv(sample_xml)


def init_db(db_path):
    con = sqlite3.connect(db_path)
    cur = con.cursor()
    cur.execute(
        """
        CREATE TABLE IF NOT EXISTS epg(
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            channel_id TEXT,
            channel_name TEXT,
            start TEXT,
            stop TEXT,
            title TEXT,
            description TEXT,
            category TEXT,
            inserted_at TEXT
        )
        """
    )
    con.commit()
    return con


def save_to_sqlite(db_path, programmes):
    con = init_db(db_path)
    cur = con.cursor()
    now = datetime.utcnow().isoformat(" ")
    rows = [
        (
            p["channel_id"],
            p["channel_name"],
            p["start"],
            p["stop"],
            p["title"],
            p["description"],
            p["category"],
            now,
        )
        for p in programmes
    ]
    cur.executemany(
        "INSERT INTO epg(channel_id, channel_name, start, stop, title, description, category, inserted_at) VALUES(?,?,?,?,?,?,?,?)",
        rows,
    )
    con.commit()
    total = cur.execute("SELECT COUNT(*) FROM epg").fetchone()[0]
    con.close()
    return total


def save_to_csv(csv_path, programmes):
    import csv

    keys = ["channel_id", "channel_name", "start", "stop", "title", "description", "category"]
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=keys)
        writer.writeheader()
        for p in programmes:
            writer.writerow({k: p.get(k, "") for k in keys})


def main():
    parser = argparse.ArgumentParser(description="EPG Scraper: fetch from multiple sources and merge")
    parser.add_argument("--url", help="Optional single XMLTV URL to scrape additionally")
    parser.add_argument("--output-db", default="epg.db", help="SQLite path (default epg.db)")
    parser.add_argument("--output-csv", default="", help="Optional CSV output path")
    parser.add_argument("--output-json", default="epg_data.json", help="Optional JSON output path")
    parser.add_argument("--output-xml", default="", help="Optional XML output path")
    parser.add_argument("--output-gz", default="", help="Optional GZ output path (for XML)")
    parser.add_argument("--no-save-db", action="store_true", help="Skip DB insert (for testing)")
    parser.add_argument("--serve", action="store_true", help="Start web server to serve EPG data")
    parser.add_argument("--port", type=int, default=5000, help="Port for web server")
    parser.add_argument("--zap2it-username", help="Zap2it username for TVGuide scraping")
    parser.add_argument("--zap2it-password", help="Zap2it password for TVGuide scraping")
    parser.add_argument("--log-level", default="INFO", help="Logging level")
    args = parser.parse_args()

    logging.basicConfig(level=args.log_level.upper(), format="%(asctime)s %(levelname)s %(message)s")

    try:
        programmes = scrape_all_sources(args)

        if args.url:
            LOG.info("Fetching additional EPG from %s", args.url)
            raw = fetch_url(args.url)
            programmes.extend(parse_xmltv(raw))

        LOG.info("Total programmes: %d", len(programmes))

        if args.output_csv:
            LOG.info("Writing CSV to %s", args.output_csv)
            save_to_csv(args.output_csv, programmes)

        if args.output_json:
            import json
            LOG.info("Writing JSON to %s", args.output_json)
            with open(args.output_json, "w", encoding="utf-8") as f:
                json.dump(programmes, f, indent=2)

        if not args.no_save_db:
            LOG.info("Saving to SQLite database %s", args.output_db)
            total = save_to_sqlite(args.output_db, programmes)
            LOG.info("Database now has %s rows", total)

        if args.serve:
            if not Flask:
                LOG.error("Flask not available for web server")
                return 1
            app = Flask(__name__)
            @app.route('/epg')
            def get_epg():
                return jsonify(programmes)
            @app.route('/')
            def index():
                return f"<h1>EPG Scraper</h1><p>Access EPG data at <a href='/epg'>/epg</a></p><p>Total programmes: {len(programmes)}</p>"
            LOG.info("Starting web server on port %d", args.port)
            app.run(host='0.0.0.0', port=args.port)

        LOG.info("Done")
        return 0
    except Exception as e:
        LOG.exception("EPG scrape failed: %s", e)
        return 1


if __name__ == "__main__":
    sys.exit(main())
