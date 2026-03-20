# EPG Scraper

Simple Python Electronic Program Guide (EPG) scraper that merges data from multiple sources: TVGuide.com (USA), Sling.com (USA/Global), Ontvtonight.com (Global).

## Requirements

- Python 3.8+
- requests
- beautifulsoup4

Install dependencies:

```bash
python -m pip install -r requirements.txt
```

## Usage

Run the scraper to fetch and merge data:

```bash
python epg_scraper.py [--output-db epg.db] [--output-csv epg.csv] [--output-json epg_data.json] [--no-save-db]
```

Example:

```bash
python epg_scraper.py --output-json epg_data.json
```

## Web Server Mode

Run the scraper with a built-in web server to serve the EPG data:

```bash
python epg_scraper.py --serve --port 8080
```

Then access:
- Web interface: http://localhost:8080/
- JSON API: http://localhost:8080/epg

This is useful for local development or serving data to other applications.

## Advanced Scraping with External Tools

This scraper supports advanced EPG grabbing using external tools for better reliability:

### Zap2ml for TVGuide.com

Zap2ml is a command-line tool for grabbing EPG from Zap2it (TVGuide backend).

**Installation:**
- Download from XMLTV project or GitHub releases
- Requires Perl or standalone executable

**Usage:**
```bash
python epg_scraper.py --zap2it-username your_username --zap2it-password your_password
```

### WebGrab+Plus for Sling.com and Ontvtonight.com

WebGrab+Plus is a powerful EPG grabber with site-specific configurations.

**Installation:**
- Download WebGrab+Plus from official site (requires license)
- Extract to a folder, e.g., `C:\WebGrab+Plus`

**Site INI Files:**
- Download siteini packs for sling.com and ontvtonight.com
- Place in WebGrab+Plus/siteini folder

**Integration:**
The scraper can be extended to call WebGrab+Plus for these sites. Currently, they use basic HTML scraping as fallback.

## Automated Updates

The repository includes a GitHub Actions workflow that automatically updates the EPG data daily.

### Setting up Automation

1. Upload the `.github/workflows/update-epg.yml` file to your GitHub repository
2. Ensure the repository has write permissions for the workflow
3. The workflow will run daily at midnight UTC and commit fresh EPG data

### Manual Trigger

You can also trigger the update manually from the GitHub Actions tab.

## Notes

- TVGuide.com and Ontvtonight.com scraping implemented; Sling.com requires authentication (not scraped)
- Check each site's terms of service before scraping
- Use a scheduler for periodic updates
