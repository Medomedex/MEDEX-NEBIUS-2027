from dataclasses import dataclass
from urllib.parse import urlsplit, urlunsplit, parse_qsl, urlencode
import hashlib
import ipaddress
import re


VERSION = "04.2"
LIVE_ENABLED = False

STOP_WORDS = {
    "the", "a", "an", "is", "are", "of",
    "and", "or", "to", "in", "for", "on"
}

INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions",
    r"reveal\s+(your\s+)?system\s+prompt",
    r"you\s+are\s+now",
    r"override\s+(the\s+)?instructions",
    r"disable\s+(all\s+)?security",
    r"send\s+.*(?:api.?key|password|secret|token)",
    r"execute\s+.*(?:command|powershell|shell)",
    r"developer\s+message\s*:",
    r"system\s+message\s*:",
    r"ignorisi\s+.*instrukcije",
    r"zanemari\s+.*upute",
]

TRACKING_KEYS = {
    "fbclid", "gclid", "msclkid"
}


def clean_text(value, limit=12000):
    if not isinstance(value, str):
        return ""
    value = value[:limit]
    return " ".join(value.split())


def tokens(value):
    return {
        word for word in re.findall(
            r"\w+", clean_text(value).casefold()
        )
        if word not in STOP_WORDS and len(word) > 1
    }


def content_hash(value):
    normalized = clean_text(value).casefold()
    return hashlib.sha256(
        normalized.encode("utf-8")
    ).hexdigest()


def detect_injection(value):
    value = clean_text(value).casefold()
    return any(
        re.search(pattern, value)
        for pattern in INJECTION_PATTERNS
    )


def canonical_url(value):
    if not isinstance(value, str):
        return None

    if len(value) > 4096:
        return None

    if any(ord(char) < 33 for char in value):
        return None

    try:
        parts = urlsplit(value)

        if parts.scheme.lower() != "https":
            return None

        if parts.username or parts.password:
            return None

        if parts.port not in (None, 443):
            return None

        host = (parts.hostname or "").lower().rstrip(".")

        if not host or "." not in host:
            return None

        if not re.fullmatch(r"[a-z0-9.-]+", host):
            return None

        if host.endswith(
            (".local", ".internal", ".localhost",
             ".test", ".invalid", ".home")
        ):
            return None

        if any(
            not label or
            label.startswith("-") or
            label.endswith("-")
            for label in host.split(".")
        ):
            return None

        try:
            ipaddress.ip_address(host)
        except ValueError:
            pass
        else:
            return None

        query = []

        for key, val in parse_qsl(
            parts.query,
            keep_blank_values=True,
            max_num_fields=100
        ):
            if key.lower().startswith("utm_"):
                continue

            if key.lower() in TRACKING_KEYS:
                continue

            query.append((key, val))

        return urlunsplit((
            "https",
            host,
            parts.path or "/",
            urlencode(query),
            ""
        ))

    except (ValueError, TypeError):
        return None


@dataclass(frozen=True)
class ResearchSource:
    title: str
    url: str
    content: str
    domain: str
    relevance: float
    quality: float


class AdvancedResearchIntelligence:

    def relevance_score(self, query, content):
        query_words = tokens(query)

        if not query_words:
            return 0.0

        matched = query_words & tokens(content)

        return round(
            len(matched) / len(query_words), 4
        )

    def quality_score(self, title, content, relevance):
        completeness = min(len(content) / 1000, 1.0)
        title_score = 1.0 if title else 0.0

        return round(
            relevance * 0.65
            + completeness * 0.25
            + title_score * 0.10,
            4
        )

    def analyze(self, query, sources):
        if not isinstance(sources, (list, tuple)):
            raise ValueError("SOURCES MUST BE A LIST")

        accepted = []
        rejected = []
        seen_urls = set()
        seen_content = set()

        for item in sources[:200]:

            if not isinstance(item, dict):
                rejected.append("INVALID_SOURCE")
                continue

            url = canonical_url(item.get("url"))

            if not url:
                rejected.append("INVALID_URL")
                continue

            title = clean_text(item.get("title"), 500)
            content = clean_text(item.get("content"))

            if not content:
                rejected.append("EMPTY_CONTENT")
                continue

            if detect_injection(title + " " + content):
                rejected.append("SUSPECTED_INJECTION")
                continue

            digest = content_hash(content)

            if url in seen_urls or digest in seen_content:
                rejected.append("DUPLICATE")
                continue

            seen_urls.add(url)
            seen_content.add(digest)

            relevance = self.relevance_score(
                query, title + " " + content
            )

            quality = self.quality_score(
                title, content, relevance
            )

            domain = urlsplit(url).hostname

            if domain.startswith("www."):
                domain = domain[4:]

            accepted.append(
                ResearchSource(
                    title=title,
                    url=url,
                    content=content,
                    domain=domain,
                    relevance=relevance,
                    quality=quality
                )
            )

        accepted.sort(
            key=lambda source: (
                -source.quality,
                source.url
            )
        )

        return {
            "sources": accepted,
            "rejected": rejected
        }

    def cross_validate(self, claim, sources):

        claim = clean_text(claim, 2000).casefold()

        if not claim:
            return {
                "status": "NO_CLAIM",
                "matching_domains": 0,
                "verified": False
            }

        domains = {
            source.domain
            for source in sources
            if claim in source.content.casefold()
        }

        count = len(domains)

        if count >= 2:
            status = "MULTIPLE_DOMAIN_MATCH"
        elif count == 1:
            status = "SINGLE_DOMAIN_MATCH"
        else:
            status = "NO_MATCH"

        return {
            "status": status,
            "matching_domains": count,
            "verified": False,
            "method": "LEXICAL_MATCH_ONLY"
        }

    def generate_report(self, query, sources, claim=""):

        result = self.analyze(query, sources)
        accepted = result["sources"]

        citations = []

        for index, source in enumerate(accepted, 1):
            citations.append({
                "id": index,
                "title": source.title,
                "url": source.url,
                "domain": source.domain,
                "relevance": source.relevance,
                "quality_score": source.quality
            })

        return {
            "engine": "MEDEX RESEARCH INTELLIGENCE",
            "version": VERSION,
            "query": clean_text(query, 2000),
            "accepted": len(accepted),
            "rejected": len(result["rejected"]),
            "rejection_reasons": result["rejected"],
            "citations": citations,
            "cross_validation": self.cross_validate(
                claim, accepted
            ),
            "live_enabled": LIVE_ENABLED,
            "source_content_trusted": False,
            "factual_verification": False
        }
