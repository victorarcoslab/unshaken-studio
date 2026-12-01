"""Formato de passagem (handoff) do Caçador de Tendências para o próximo agente.

Um arquivo por dia: data/handoff/YYYY-MM-DD.json, validado por DailyHandoff.
Todo o conteúdo dos campos de texto é em inglês (regra do escritório).
"""
from __future__ import annotations
from typing import Literal
from pydantic import BaseModel, Field


# ---------- Sinais brutos (coleta) ----------

class VideoSignal(BaseModel):
    platform: Literal["youtube", "tiktok"]
    id: str
    url: str
    title: str
    channel: str = ""
    published_at: str | None = None
    views: int = 0
    likes: int = 0
    comments: int = 0
    duration_sec: int | None = None
    hashtags: list[str] = []
    views_per_hour: float = 0.0
    engagement_rate: float = 0.0


class HashtagSignal(BaseModel):
    platform: Literal["youtube", "tiktok"]
    tag: str                      # sem '#', minúsculo
    rank: int | None = None       # posição na lista de populares (TikTok)
    posts: int | None = None
    views: int | None = None
    trend: list[float] = []       # curva recente, se a fonte fornecer
    is_new: bool = False


class Snapshot(BaseModel):
    collected_at: str
    videos: list[VideoSignal] = []
    hashtags: list[HashtagSignal] = []
    source_status: dict[str, str] = {}   # ex.: {"youtube": "ok (212 videos)", "tiktok": "error: ..."}


# ---------- Saída para o próximo agente ----------

class SourceRef(BaseModel):
    platform: Literal["youtube", "tiktok"]
    kind: Literal["video", "hashtag"]
    ref: str = Field(description="Video URL or hashtag (without #)")
    metric: str = Field(description="Short evidence, e.g. '1.2M views in 20h' or 'rank 4, +35% posts'")


class VideoTopic(BaseModel):
    slot: int = Field(description="1..5, order of priority for the day")
    working_title: str = Field(description="Working title in English, max ~70 chars")
    angle: str = Field(description="The specific take that makes this video different")
    summary: str = Field(description="2-3 sentences: what the video is about")
    why_now: str = Field(description="Why this is trending today, citing the signals")
    format: Literal["listicle", "explainer", "story", "myth_vs_fact", "how_to", "news_reaction", "comparison", "challenge"]
    target_length_sec: int = Field(description="Suggested length in seconds, 60-90 (never under 60)")
    hook_options: list[str] = Field(description="3 alternative opening lines (first 2 seconds)")
    key_points: list[str] = Field(description="4-6 beats the script should cover, enough for 60-90 seconds")
    hashtags: list[str] = Field(description="5-8 hashtags to post with, without #, mix of trending + niche")
    sources: list[SourceRef] = Field(description="The trend signals that justify this topic")
    trend_score: int = Field(description="0-100, strength of the trend signal")
    confidence: Literal["low", "medium", "high"]
    risk_flags: list[str] = Field(description="e.g. 'needs financial-advice disclaimer', 'fact-check figure X'. Empty if none")
    series: dict | None = Field(default=None, description="Set ONLY by the Series Creator (criador-de-series): "
                                "{id, part, note, previous}. Leave empty when choosing topics.")


class TopicPicks(BaseModel):
    """O que o Claude devolve (validado por structured outputs)."""
    topics: list[VideoTopic]


class DailyHandoff(BaseModel):
    schema_version: str = "1.0"
    agent: str = "trend-hunter"
    date: str
    generated_at: str
    niche: str
    language: str = "en"
    region: str
    method: Literal["session", "claude", "heuristic"]
    snapshots_used: int
    source_status: dict[str, str]
    topics: list[VideoTopic]
    top_hashtags: list[dict] = Field(default=[], description="Ranked hashtags of the day, for reference")
