import ipaddress
import json
import math
import os
import urllib.request
import urllib.error

from urllib.parse import urlsplit

from core.cost_guard import PersistentCostGuard
from integrations.nebius import NoRedirect
from core.response_validator import ResponseValidator


class TavilyValidationError(RuntimeError):
    pass


class TavilyAdapter:

    ENDPOINT = "https://api.tavily.com/search"

    MAX_BYTES = 1048576

    def __init__(
        self,
        live=False,
        cost_guard=None
    ):

        if live and not isinstance(
            cost_guard, PersistentCostGuard
        ):

            raise ValueError(
                "PERSISTENT TAVILY BUDGET REQUIRED"
            )

        self.live = live
        self.cost_guard = cost_guard

        self.opener = urllib.request.build_opener(
            NoRedirect()
        )

    @staticmethod
    def validate_query(query):

        if (
            not isinstance(query, str)
            or not query.strip()
            or len(query) > 500
        ):

            raise ValueError("INVALID SEARCH QUERY")

        return query.strip()

    @staticmethod
    def validate_url(url):

        if not isinstance(url, str):
            raise TavilyValidationError("INVALID URL")

        if len(url) > 2048:
            raise TavilyValidationError("URL TOO LONG")

        if (
            "\\" in url
            or any(ord(c) < 33 for c in url)
        ):

            raise TavilyValidationError("UNSAFE URL")

        try:

            parsed = urlsplit(url)

            hostname = parsed.hostname

            if (
                parsed.scheme not in ("http", "https")
                or not hostname
                or parsed.username is not None
                or parsed.password is not None
                or parsed.port not in (None, 80, 443)
            ):

                raise TavilyValidationError(
                    "UNSAFE URL"
                )

        except ValueError:

            raise TavilyValidationError(
                "INVALID URL FORMAT"
            ) from None

        host = hostname.lower().rstrip(".")

        if (
            "." not in host
            or host.endswith((
                ".localhost",
                ".local",
                ".internal",
                ".test",
                ".invalid"
            ))
            or host == "localhost"
        ):

            raise TavilyValidationError(
                "NONPUBLIC HOST"
            )

        try:

            address = ipaddress.ip_address(host)

        except ValueError:

            address = None

        if address is not None:

            raise TavilyValidationError(
                "IP ADDRESS URL REJECTED"
            )

        return url

    def validate_results(
        self,
        data,
        max_results
    ):

        if not isinstance(data, dict):

            raise TavilyValidationError(
                "INVALID RESPONSE"
            )

        results = data.get("results")

        if (
            not isinstance(results, list)
            or len(results) > max_results
        ):

            raise TavilyValidationError(
                "INVALID SEARCH RESULTS"
            )

        sources = []
        seen = set()

        for item in results:

            if not isinstance(item, dict):

                raise TavilyValidationError(
                    "INVALID SOURCE"
                )

            url = self.validate_url(
                item.get("url")
            )

            title = item.get("title")
            content = item.get("content")
            score = item.get("score")

            if (
                not isinstance(title, str)
                or not title.strip()
                or len(title) > 500
            ):

                raise TavilyValidationError(
                    "INVALID SOURCE TITLE"
                )

            if (
                not isinstance(content, str)
                or not content.strip()
                or len(content) > 20000
            ):

                raise TavilyValidationError(
                    "INVALID SOURCE CONTENT"
                )

            if (
                type(score) not in (int, float)
                or not 0 <= score <= 1
                or not math.isfinite(score)
            ):

                raise TavilyValidationError(
                    "INVALID RELEVANCE SCORE"
                )

            if url in seen:
                continue

            seen.add(url)

            sources.append({
                "url": url,
                "title": title.strip(),
                "content": content.strip()[:4000],
                "relevance_score": float(score),
                "trusted_instructions": False,
                "fact_verified": False
            })

        return sources

    def search(
        self,
        query,
        max_results=5
    ):

        query = self.validate_query(query)

        if (
            type(max_results) is not int
            or not 1 <= max_results <= 5
        ):

            raise ValueError(
                "INVALID RESULT LIMIT"
            )

        if not self.live:

            raise RuntimeError(
                "LIVE TAVILY DISABLED"
            )

        if os.getenv("MEDEX_TAVILY_LIVE") != "1":

            raise RuntimeError(
                "TAVILY LIVE APPROVAL REQUIRED"
            )

        key = os.getenv("TAVILY_API_KEY")

        if not key:

            raise RuntimeError(
                "TAVILY API KEY MISSING"
            )

        payload = {
            "query": query,
            "search_depth": "basic",
            "max_results": max_results,
            "auto_parameters": False,
            "include_answer": False,
            "include_raw_content": False,
            "include_images": False
        }

        request = urllib.request.Request(
            self.ENDPOINT,
            data=json.dumps(
                payload
            ).encode("utf-8"),
            headers={
                "Authorization": "Bearer " + key,
                "Content-Type": "application/json"
            },
            method="POST"
        )

        # Separate Tavily database required by
        # the future live configuration.
        #
        # Reservation units are local accounting
        # placeholders, not actual LLM tokens.

        reservation = self.cost_guard.reserve(
            "tavily-basic-search", 1, 1
        )

        success = False

        try:

            try:

                with self.opener.open(
                    request, timeout=30
                ) as response:

                    raw = response.read(
                        self.MAX_BYTES + 1
                    )

            except urllib.error.HTTPError as error:

                raise RuntimeError(
                    f"Tavily HTTP {error.code}"
                ) from None

            except urllib.error.URLError:

                raise RuntimeError(
                    "TAVILY CONNECTION FAILED"
                ) from None

            data = ResponseValidator().parse(raw)

            sources = self.validate_results(
                data, max_results
            )

            success = True

            return {
                "provider": "Tavily",
                "search_depth": "basic",
                "sources": sources,
                "source_count": len(sources),
                "reservation_id": reservation,
                "fact_verified": False
            }

        finally:

            self.cost_guard.finish(
                reservation,
                success
            )