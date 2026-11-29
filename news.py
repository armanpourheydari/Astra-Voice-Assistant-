from dataclasses import dataclass, asdict
from typing import List, Dict, Any
import feedparser
import requests
from email.utils import parsedate_to_datetime


@dataclass
class NewsItem:
    source: str
    title: str
    summary: str
    link: str
    published: str
    author: str
    category: str
    image: str
    tags: list
    raw: dict


class RSSNewsProvider:
    def __init__(self, source_name: str, feed_url: str):
        self.source_name = source_name
        self.feed_url = feed_url

    def get_news(self, limit=20) -> List[NewsItem]:
        feed = feedparser.parse(self.feed_url)

        items = []

        for entry in feed.entries[:limit]:

            image = ""

            if "media_content" in entry:
                try:
                    image = entry.media_content[0]["url"]
                except:
                    pass

            published = ""

            if "published_parsed" in entry:
                try:
                    published = parsedate_to_datetime(
                        entry.published
                    ).isoformat()
                except:
                    published = entry.get("published", "")

            items.append(
                NewsItem(
                    source=self.source_name,
                    title=entry.get("title", ""),
                    summary=entry.get("summary", ""),
                    link=entry.get("link", ""),
                    published=published,
                    author=entry.get("author", ""),
                    category=entry.get("category", ""),
                    image=image,
                    tags=[
                        tag.term
                        for tag in entry.get("tags", [])
                    ] if "tags" in entry else [],
                    raw=dict(entry)
                )
            )

        return items


class NewsAggregator:

    def __init__(self):

        self.providers = [

            RSSNewsProvider(
                "Tasnim",
                "https://www.tasnimnews.com/fa/rss/feed/0/0/0"
            ),

            RSSNewsProvider(
                "ISNA",
                "https://www.isna.ir/rss"
            ),

            RSSNewsProvider(
                "IRNA",
                "https://www.irna.ir/rss"
            ),

            RSSNewsProvider(
                "Mehr",
                "https://www.mehrnews.com/rss"
            ),
        ]

    def get_latest_news(self, limit_per_source=20):

        news = []

        for provider in self.providers:

            try:
                news.extend(
                    provider.get_news(limit_per_source)
                )

            except Exception as e:

                print(
                    f"{provider.source_name} failed:",
                    str(e)
                )

        news.sort(
            key=lambda x: x.published,
            reverse=True
        )

        return news

    def get_json(self, limit_per_source=20):

        return [
            asdict(item)
            for item in self.get_latest_news(limit_per_source)
        ]


if __name__ == "__main__":

    aggregator = NewsAggregator()

    news = aggregator.get_json(10)

    for item in news:

        print(item["title"])
        print(item["summary"][:150])
        print(item["link"])
        print("-" * 50)