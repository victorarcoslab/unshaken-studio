"""Formato do Rei do SEO: um pacote de publicação por vídeo, para TikTok e YouTube Shorts.

Arquivo do dia: data/seo/AAAA-MM-DD.json (DailySeo). Todo texto é em inglês.
"""
from __future__ import annotations
from typing import Literal, Optional
from pydantic import BaseModel, Field


class Claim(BaseModel):
    claim: str = Field(description="A promise or fact the title/cover/caption makes (e.g. '$27M became $2.6B')")
    evidence: str = Field(description="Exact words from the video's narration that back it up")


class YouTube(BaseModel):
    title: str = Field(description="Shorts title, ideal 35-70 chars, max 100. Primary keyword early. No hashtags.")
    description: str = Field(description="Line 1 = keyword-rich hook (<=150 chars). Then 1-3 short lines on what the "
                                         "viewer learns, the disclaimer if any, and 2-4 hashtags at the end incl. #shorts")
    tags: list[str] = Field(description="6-15 search tags (phrases ok), total <= 500 chars, most specific first")


class TikTok(BaseModel):
    caption: str = Field(description="Line 1 = the hook with the primary keyword (people search TikTok like Google). "
                                     "1-2 short lines, disclaimer if any. Hashtags NOT included here.")
    hashtags: list[str] = Field(description="3-6 hashtags without #: 1-2 broad, 2-3 niche, 1 trending today")
    cover_text: str = Field(description="Max 6 words for the cover/first frame, matches the title's promise")


class SeoDraft(BaseModel):
    primary_keyword: str = Field(description="The search phrase this video should rank for, e.g. 'emergency fund'")
    secondary_keywords: list[str] = Field(description="2-6 related search phrases used in description/tags")
    youtube: YouTube
    tiktok: TikTok
    title_variants: list[str] = Field(description="2-4 alternative titles for later A/B tests, all truthful")
    claims: list[Claim] = Field(description="Every promise/number in titles, cover and captions, with narration evidence")
    rationale: str = Field(description="One or two lines: why this title will get clicks and why it is honest")


class SeoPackage(SeoDraft):
    slot: int
    date: str
    video_title_from_script: str
    video_file: Optional[str] = None
    video_status: str = Field(description="Status from Video Creator's manifest, or 'not_rendered'")
    duration_sec: Optional[float] = None
    disclaimer: str = ""
    method: Literal["session", "heuristic"] = "session"
    status: Literal["ready", "needs_review"] = "ready"
    review_notes: list[str] = []
    checks: dict = {}


class DailySeo(BaseModel):
    schema_version: str = "1.0"
    agent: str = "seo_king"
    date: str
    generated_at: str
    language: str = "en"
    items: list[SeoPackage]
