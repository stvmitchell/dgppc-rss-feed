
import requests
from bs4 import BeautifulSoup
from xml.etree.ElementTree import Element, SubElement, ElementTree
from email.utils import format_datetime
from datetime import datetime, timezone
from urllib.parse import urljoin
import re

# DGPPC newsletter source
SOURCE_URL = (
    "https://medicine.unimelb.edu.au/"
    "school-structure/general-practice-and-primary-care/"
    "newsletter/gp-newsletter/newsletter-issue-4-2026"
)

BASE_URL = "https://medicine.unimelb.edu.au"
OUTPUT_FILE = "feed.xml"

HEADERS = {
    "User-Agent": "Mozilla/5.0 (compatible; DGPPC-RSS-Bot/1.0)"
}

def get_page(url):
    response = requests.get(url, headers=HEADERS, timeout=30)
    response.raise_for_status()
    return BeautifulSoup(response.text, "html.parser")

def clean_text(value):
    return re.sub(r"\s+", " ", value or "").strip()

def get_article(url):
    soup = get_page(url)

    def meta(*names):
        for name in names:
            tag = soup.find("meta", attrs={"property": name})
            if not tag:
                tag = soup.find("meta", attrs={"name": name})
            if tag and tag.get("content"):
                return clean_text(tag["content"])
        return ""

    title = meta("og:title") or (
        soup.find("h1").get_text(" ", strip=True)
        if soup.find("h1") else ""
    )

    description = (
        meta("og:description", "description")
        or ""
    )

    image = meta("og:image", "twitter:image")
    if image:
        image = urljoin(url, image)

    published = meta("article:published_time")

    return {
        "title": title,
        "description": description,
        "image": image,
        "url": url,
        "published": published
    }

def build_feed():
    print("Checking DGPPC newsletter...")
    soup = get_page(SOURCE_URL)

    article_urls = []
    for link in soup.find_all("a", href=True):
        url = urljoin(SOURCE_URL, link["href"]).split("#")[0]
        if "/news-and-events/" in url and url not in article_urls:
            article_urls.append(url)

    print(f"Found {len(article_urls)} article links.")

    rss = Element(
        "rss",
        {
            "version": "2.0",
            "xmlns:media": "http://search.yahoo.com/mrss/"
        }
    )

    channel = SubElement(rss, "channel")
    SubElement(channel, "title").text = "DGPPC News"
    SubElement(channel, "link").text = SOURCE_URL
    SubElement(channel, "description").text = (
        "News and announcements from the University of "
        "Melbourne Department of General Practice and Primary Care."
    )
    SubElement(channel, "language").text = "en-au"

    for url in article_urls:
        try:
            story = get_article(url)

            if not story["title"]:
                continue

            item = SubElement(channel, "item")
            SubElement(item, "title").text = story["title"]
            SubElement(item, "link").text = url
            SubElement(item, "guid", {"isPermaLink": "true"}).text = url
            SubElement(item, "description").text = (
                story["description"] or story["title"]
            )

            date = datetime.now(timezone.utc)
            if story["published"]:
                try:
                    date = datetime.fromisoformat(
                        story["published"].replace("Z", "+00:00")
                    )
                except ValueError:
                    pass

            SubElement(item, "pubDate").text = format_datetime(date)

            if story["image"]:
                SubElement(
                    item,
                    "media:content",
                    {
                        "url": story["image"],
                        "medium": "image"
                    }
                )
                SubElement(
                    item,
                    "media:thumbnail",
                    {"url": story["image"]}
                )

            print("Added:", story["title"])

        except Exception as error:
            print("Could not retrieve", url, error)

    ElementTree(rss).write(
        OUTPUT_FILE,
        encoding="utf-8",
        xml_declaration=True
    )

    print("RSS feed created successfully.")

if __name__ == "__main__":
    build_feed()
