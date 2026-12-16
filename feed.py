
import requests
from bs4 import BeautifulSoup
from xml.etree.ElementTree import Element, SubElement, ElementTree
from email.utils import format_datetime
from datetime import datetime, timezone
from urllib.parse import urljoin
import re

BASE_URL = "https://medicine.unimelb.edu.au"

NEWSLETTER_URL = (
    BASE_URL + "/school-structure/general-practice-and-primary-care/"
    "newsletter/gp-newsletter/newsletter-issue-4-2026"
)

ARCHIVE_URL = (
    BASE_URL + "/school-structure/general-practice-and-primary-care/"
    "news-and-events/awards-and-achievements"
)

OUTPUT_FILE = "feed.xml"

HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept": (
        "text/html,application/xhtml+xml,application/xml;"
        "q=0.9,image/avif,image/webp,*/*;q=0.8"
    ),
    "Accept-Language": "en-AU,en;q=0.9"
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

    title_tag = soup.find("h1")
    title = meta("og:title") or (
        title_tag.get_text(" ", strip=True) if title_tag else ""
    )

    description = meta("og:description", "description")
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


def get_newsletter_stories():
    print("Checking newsletter...")
    soup = get_page(NEWSLETTER_URL)

    article_urls = []

    for link in soup.find_all("a", href=True):
        url = urljoin(NEWSLETTER_URL, link["href"]).split("#")[0]

        if (
            "/news-and-events/" in url
            and url not in article_urls
            and url != ARCHIVE_URL
        ):
            article_urls.append(url)

    stories = []

    for url in article_urls:
        try:
            story = get_article(url)

            if story["title"]:
                stories.append(story)
                print("Newsletter story:", story["title"])

        except Exception as error:
            print("Could not retrieve", url, error)

    return stories


def get_archive_stories():
    print("Checking Awards & Achievements archive...")
    soup = get_page(ARCHIVE_URL)

    stories = []
    headings = soup.find_all(["h3", "h4"])

    for heading in headings:
        if heading.name != "h4":
            continue

        title = clean_text(heading.get_text(" ", strip=True))

        if not title:
            continue

        description_parts = []
        image = ""
        article_url = ""

        # Collect content until the next story or month heading.
        for element in heading.find_all_next():
            if element.name in ["h3", "h4"]:
                break

            if element.name == "p":
                text = clean_text(element.get_text(" ", strip=True))
                if text:
                    description_parts.append(text)

            if element.name == "img" and not image:
                image = (
                    element.get("src")
                    or element.get("data-src")
                    or element.get("data-lazy-src")
                    or ""
                )
                if image:
                    image = urljoin(ARCHIVE_URL, image)

            if element.name == "a" and element.get("href"):
                href = element["href"]
                if "Read more" in element.get_text(" ", strip=True):
                    article_url = urljoin(ARCHIVE_URL, href)

        if not article_url:
            slug = re.sub(r"[^a-z0-9]+", "-", title.lower()).strip("-")
            article_url = ARCHIVE_URL + "#" + slug

        stories.append({
            "title": title,
            "description": " ".join(description_parts) or title,
            "image": image,
            "url": article_url,
            "published": ""
        })

        print("Archive story:", title)

    return stories


def build_feed():
    stories = get_newsletter_stories()
    stories.extend(get_archive_stories())

    # Remove duplicates using the story title.
    unique_stories = []
    seen = set()

    for story in stories:
        key = story["title"].lower().strip()

        if key not in seen:
            seen.add(key)
            unique_stories.append(story)

    rss = Element(
        "rss",
        {
            "version": "2.0",
            "xmlns:media": "http://search.yahoo.com/mrss/"
        }
    )

    channel = SubElement(rss, "channel")
    SubElement(channel, "title").text = "DGPPC News"
    SubElement(channel, "link").text = ARCHIVE_URL
    SubElement(channel, "description").text = (
        "News, announcements and achievements from the "
        "University of Melbourne Department of General "
        "Practice and Primary Care."
    )
    SubElement(channel, "language").text = "en-au"

    for story in unique_stories:
        item = SubElement(channel, "item")

        SubElement(item, "title").text = story["title"]
        SubElement(item, "link").text = story["url"]
        SubElement(item, "guid", {"isPermaLink": "true"}).text = story["url"]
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
                {"url": story["image"], "medium": "image"}
            )
            SubElement(
                item,
                "media:thumbnail",
                {"url": story["image"]}
            )

    ElementTree(rss).write(
        OUTPUT_FILE,
        encoding="utf-8",
        xml_declaration=True
    )

    print(f"RSS feed created with {len(unique_stories)} stories.")


if __name__ == "__main__":
    build_feed()
