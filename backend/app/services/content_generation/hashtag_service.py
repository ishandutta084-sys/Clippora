"""
Hashtag Generation Engine for Clippora (Phase 6, Task 6.4).

Extracts grounded keywords and multi-word concepts from saved transcript text,
candidate category metadata, and optional title/description context to produce
normalized, grouped, case-insensitively unique hashtags without inventing
trending claims or irrelevant tags.
"""

import re
from collections import Counter
from typing import Dict, List, Optional, Sequence, Tuple, Union

from pydantic import BaseModel

from app.core.config import settings
from app.services.content_generation.deterministic_provider import (
    SQLiteContentRepository,
    prepare_content_generation_input,
)
from app.services.content_generation.models import (
    ClipContentRecord,
    ContentGenerationError,
    ContentGenerationInput,
    ContentGenerationStatus,
    ContentValidationError,
    ContentValidationResult,
    GeneratedContentDraft,
    GenerationMethod,
    HashtagGroup,
    HashtagItem,
    TargetPlatform,
)

_TOKEN_RE = re.compile(r"[A-Za-z0-9][A-Za-z0-9'_-]*")
_VALID_TAG_RE = re.compile(r"^#[A-Za-z0-9]+$")

_STOPWORDS = {
    "a", "about", "above", "after", "again", "against", "all", "an", "and",
    "any", "are", "as", "at", "be", "been", "being", "both", "but", "by",
    "can", "could", "did", "do", "does", "doing", "done", "during", "each",
    "else", "for", "from", "get", "got", "had", "has", "have", "having", "he",
    "her", "here", "hers", "him", "his", "how", "i", "if", "in", "into", "is",
    "it", "its", "just", "know", "like", "made", "make", "many", "may", "me",
    "might", "more", "most", "much", "must", "my", "no", "nor", "not", "now",
    "of", "off", "on", "once", "one", "only", "or", "other", "our", "out",
    "over", "own", "said", "same", "say", "see", "she", "should", "so", "some",
    "such", "take", "than", "that", "the", "their", "them", "then", "there",
    "these", "they", "this", "those", "through", "to", "too", "under", "until",
    "up", "us", "very", "was", "we", "were", "what", "when", "where", "which",
    "while", "who", "whom", "why", "will", "with", "would", "you", "your",
    "yours",
}

_GENERIC_FILLER_WORDS = {
    "actually", "also", "always", "another", "anything", "around", "basically",
    "because", "before", "better", "came", "come", "completely", "definitely",
    "else", "even", "ever", "every", "everyone", "everything", "first", "good",
    "great", "going", "happen", "happened", "helps", "important", "keep", "keeps",
    "kind", "little", "look", "lot", "lots", "makes", "making", "maybe", "mean",
    "means", "need", "never", "new", "next", "nothing", "okay", "part", "people",
    "person", "place", "point", "pretty", "probably", "put", "quite", "really",
    "right", "second", "seem", "seems", "show", "shows", "simple", "simply",
    "something", "sometimes", "started", "still", "stuff", "sure", "takes",
    "taking", "tell", "telling", "thank", "thanks", "thing", "things", "think",
    "thinking", "thought", "time", "times", "today", "together", "told", "took",
    "tried", "try", "trying", "turn", "turned", "two", "used", "using", "want",
    "wanted", "way", "ways", "well", "went", "work", "worked", "works", "year",
    "years",
    # Ban generic social spam / unverified trend words
    "viral", "trending", "fyp", "foryou", "foryoupage", "explore", "explorepage",
    "subscribe", "follow", "like", "share", "comment", "video", "videos", "clip",
}

_BANNED_SPAM_TAGS = {
    "#fyp", "#viral", "#trending", "#foryou", "#foryoupage", "#explorepage",
    "#blowthisup", "#goviral", "#subscribe", "#followme",
}

_CATEGORY_HASHTAGS: Dict[str, List[str]] = {
    "educational": ["EducationalContent", "KnowledgeSharing", "HowItWorks"],
    "storytelling": ["Storytelling", "RealStories"],
    "funny": ["Humor", "ComedyClip"],
    "emotional": ["MeaningfulMoments", "HumanStories"],
    "controversial": ["Perspective", "OpenDiscussion"],
    "surprising": ["DidYouKnow", "SurprisingFacts"],
    "motivational": ["Mindset", "PersonalGrowth"],
    "opinion": ["PointOfView", "Commentary"],
}


class HashtagGenerationResult(BaseModel):
    """Structured result of grounded hashtag generation and persistence."""

    clip_id: str
    video_id: str
    candidate_id: Optional[str] = None
    hashtags: List[str]
    hashtag_items: List[HashtagItem]
    validation: ContentValidationResult
    record: Optional[ClipContentRecord] = None


# ---------------------------------------------------------------------------
# Keyword Extraction & Normalization
# ---------------------------------------------------------------------------

def normalize_hashtag(raw_term: str) -> Optional[str]:
    """
    Convert a word or multi-word concept into a valid PascalCase `#Hashtag`.
    Returns None if empty, purely numeric, or shorter than 3 characters.
    """
    words = re.findall(r"[A-Za-z0-9]+", raw_term or "")
    if not words:
        return None

    pascal = "".join(w[0].upper() + w[1:] if len(w) > 1 else w.upper() for w in words)
    if len(pascal) < 3 or pascal.isdigit():
        return None

    tag = f"#{pascal}"
    if tag.lower() in _BANNED_SPAM_TAGS or not _VALID_TAG_RE.match(tag):
        return None
    return tag


def extract_grounded_keywords(
    text: str,
    *,
    supporting_text: str = "",
) -> Tuple[List[str], List[str]]:
    """
    Extract meaningful bigrams (multi-word concepts) and unigrams from text
    using stopword/generic-term filtering and frequency ranking.
    Returns `(phrases, unigrams)`.
    """
    combined = f"{text} {supporting_text}".strip()
    raw_tokens = _TOKEN_RE.findall(combined)

    cleaned_tokens: List[str] = []
    for tok in raw_tokens:
        low = tok.lower().strip("'_-")
        if not low or len(low) < 3 or low.isdigit():
            cleaned_tokens.append("")
            continue
        if low in _STOPWORDS or low in _GENERIC_FILLER_WORDS:
            cleaned_tokens.append("")
            continue
        cleaned_tokens.append(low)

    unigram_counts: Counter[str] = Counter(t for t in cleaned_tokens if t)
    bigram_counts: Counter[str] = Counter()
    for i in range(len(cleaned_tokens) - 1):
        a, b = cleaned_tokens[i], cleaned_tokens[i + 1]
        if a and b and a != b:
            bigram_counts[f"{a} {b}"] += 1

    # Prioritize repeated bigrams, then single-occurrence bigrams, then frequent unigrams
    ranked_bigrams = [
        phrase for phrase, _ in sorted(
            bigram_counts.items(),
            key=lambda kv: (-kv[1], -len(kv[0]), kv[0]),
        )
    ]
    ranked_unigrams = [
        word for word, _ in sorted(
            unigram_counts.items(),
            key=lambda kv: (-kv[1], -len(kv[0]), kv[0]),
        )
    ]
    return ranked_bigrams, ranked_unigrams


# ---------------------------------------------------------------------------
# Grouped Hashtag Generator
# ---------------------------------------------------------------------------

class DeterministicHashtagGenerator:
    """
    Implements `HashtagGenerator` using local keyword extraction, category
    metadata, and strict quality/relevance filtering.
    """

    def generate_grouped(
        self,
        context: ContentGenerationInput,
        *,
        supporting_title: Optional[str] = None,
        supporting_description: Optional[str] = None,
        target_count: Optional[int] = None,
        max_count: Optional[int] = None,
    ) -> List[HashtagItem]:
        max_allowed = max_count or settings.content_max_hashtag_count
        desired = min(
            target_count or settings.content_target_hashtag_count,
            max_allowed,
        )

        supporting = " ".join(p for p in (supporting_title, supporting_description) if p)
        phrases, unigrams = extract_grounded_keywords(
            context.clip_transcript_text,
            supporting_text=supporting,
        )

        items: List[HashtagItem] = []
        seen_lower: set[str] = set()

        def _try_add(term: str, group: HashtagGroup) -> bool:
            if len(items) >= desired:
                return False
            tag = normalize_hashtag(term)
            if not tag or tag.lower() in seen_lower:
                return False
            seen_lower.add(tag.lower())
            items.append(HashtagItem(tag=tag, group=group, source_term=term))
            return True

        # Reserve room for niche/general tags when category is known so topic unigrams don't crowd them out
        cat_key = (context.candidate_category or "unknown").strip().lower()
        cat_candidates = _CATEGORY_HASHTAGS.get(cat_key, [])
        reserved_slots = min(2, len(cat_candidates)) + 1 if cat_candidates else 1
        topic_cap = max(1, desired - reserved_slots) if desired > 2 else desired

        # 1. Topic-specific multi-word concepts (up to 4)
        topic_phrases_added = 0
        for phrase in phrases:
            if topic_phrases_added >= 4 or len(items) >= topic_cap:
                break
            if _try_add(phrase, HashtagGroup.TOPIC):
                topic_phrases_added += 1

        # 2. Topic-specific unigrams (up to topic_cap)
        for word in unigrams:
            if len(items) >= topic_cap:
                break
            _try_add(word, HashtagGroup.TOPIC)

        # 3. Niche / category-specific tags (only when category is known)
        for cat_tag in cat_candidates:
            if len(items) >= desired:
                break
            _try_add(cat_tag, HashtagGroup.NICHE_CATEGORY)

        # 4. General content-category tags (only if we already have at least 1 topic tag)
        if any(it.group == HashtagGroup.TOPIC for it in items):
            for gen_tag in ("ShortClip", "VideoSummary"):
                if len(items) >= desired:
                    break
                _try_add(gen_tag, HashtagGroup.GENERAL_CONTENT)

        # 5. Fill any remaining slots with additional topic unigrams
        for word in unigrams:
            if len(items) >= desired:
                break
            _try_add(word, HashtagGroup.TOPIC)

        return items

    def generate_hashtags(
        self,
        context: ContentGenerationInput,
        platform: TargetPlatform,
    ) -> List[str]:
        return [item.tag for item in self.generate_grouped(context)]


# ---------------------------------------------------------------------------
# Validation & Entry Point
# ---------------------------------------------------------------------------

def validate_hashtags(
    items: Sequence[HashtagItem],
    *,
    max_count: Optional[int] = None,
) -> ContentValidationResult:
    """Validate hashtag syntax, uniqueness, count bounds, and non-spam rules."""
    max_allowed = max_count or settings.content_max_hashtag_count
    errors: List[str] = []
    warnings: List[str] = []

    if len(items) > max_allowed:
        errors.append(f"Hashtag count ({len(items)}) exceeds maximum ({max_allowed}).")

    if not items:
        warnings.append("Insufficient meaningful keywords in transcript; returned 0 hashtags.")

    seen_lower: set[str] = set()
    for item in items:
        tag = item.tag
        if not tag.startswith("#") or not _VALID_TAG_RE.match(tag):
            errors.append(f"Invalid hashtag format: '{tag}'.")
        if " " in tag:
            errors.append(f"Hashtag cannot contain spaces: '{tag}'.")
        if tag.lower() in seen_lower:
            errors.append(f"Duplicate hashtag detected: '{tag}'.")
        seen_lower.add(tag.lower())
        if tag.lower() in _BANNED_SPAM_TAGS:
            errors.append(f"Disallowed generic/misleading trend hashtag: '{tag}'.")

    return ContentValidationResult(
        is_valid=len(errors) == 0,
        errors=errors,
        warnings=warnings,
    )


def generate_hashtags_for_clip(
    clip_id: str,
    *,
    target_platform: Optional[Union[TargetPlatform, str]] = None,
    language: Optional[str] = None,
    candidate_category: str = "unknown",
    supporting_title: Optional[str] = None,
    supporting_description: Optional[str] = None,
    target_count: Optional[int] = None,
    max_count: Optional[int] = None,
    require_candidate: bool = False,
    persist: bool = True,
) -> HashtagGenerationResult:
    """
    Generate, validate, and optionally persist grounded hashtags for an
    existing rendered clip without overwriting earlier content versions.
    """
    context = prepare_content_generation_input(
        clip_id=clip_id,
        target_platform=target_platform,
        language=language,
        candidate_category=candidate_category,
    )
    if require_candidate and not context.candidate_id:
        raise ContentGenerationError(f"Clip '{clip_id}' has no associated candidate_id.")

    generator = DeterministicHashtagGenerator()
    items = generator.generate_grouped(
        context,
        supporting_title=supporting_title,
        supporting_description=supporting_description,
        target_count=target_count,
        max_count=max_count,
    )
    validation = validate_hashtags(items, max_count=max_count)
    if not validation.is_valid:
        raise ContentValidationError("; ".join(validation.errors))

    tags = [it.tag for it in items]
    record: Optional[ClipContentRecord] = None
    if persist:
        draft = GeneratedContentDraft(
            target_platform=context.target_platform,
            language=context.language,
            generation_method=GenerationMethod.DETERMINISTIC_TEMPLATE,
            hashtags=tags,
            hashtag_items=items,
        )
        repo = SQLiteContentRepository()
        record = repo.save_content(context, draft, status=ContentGenerationStatus.COMPLETED)

    return HashtagGenerationResult(
        clip_id=context.clip_id,
        video_id=context.video_id,
        candidate_id=context.candidate_id,
        hashtags=tags,
        hashtag_items=items,
        validation=validation,
        record=record,
    )
