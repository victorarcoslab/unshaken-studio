"""Contrato de saída do Narrador para o Criador de Vídeo (agente #3).

Formato combinado com o Criador de Vídeo. Por dia, a pasta data/audio/AAAA-MM-DD/ tem:
  slot-N.mp3              áudio só de voz, sem música, sem normalização agressiva
  slot-N.alignment.json   resposta crua do endpoint with-timestamps (sem o áudio base64)
  manifest.json           DailyNarration (abaixo)
Tempos em segundos, contados do início do arquivo de áudio.
"""
from __future__ import annotations
from typing import Literal, Optional
from pydantic import BaseModel, Field


class Word(BaseModel):
    i: int
    text: str = Field(description="Palavra como falada, com pontuação (ex.: 'deal.')")
    clean: str = Field(description="Sem pontuação, para a legenda")
    start: float
    end: float
    beat: int = Field(description="Índice do beat do roteiro (0 = hook)")


class BeatTiming(BaseModel):
    index: int
    section: str
    start: float
    end: float
    voiceover: str
    on_screen_text: str
    visual: str


class CaptionChunk(BaseModel):
    """Sugestão de agrupamento para legenda dinâmica. O Criador de Vídeo decide o estilo."""
    text: str
    start: float
    end: float
    word_ids: list[int]
    emphasis: list[int] = Field(default=[], description="word ids que merecem destaque (números, palavras do on_screen_text)")


class Narration(BaseModel):
    slot: int
    title: str
    status: Literal["ready", "needs_review", "too_short", "too_long", "failed"]
    review_notes: list[str] = []
    script_status: str = Field(description="status que veio do Roteirista")
    audio: Optional[str] = Field(description="Nome do arquivo, relativo à pasta do manifest")
    alignment: Optional[str] = Field(description="Alinhamento cru por caractere, relativo à pasta do manifest")
    voice_id: str
    model_id: str
    output_format: Optional[str] = None
    duration_sec: Optional[float] = None
    speech_start: Optional[float] = None
    speech_end: Optional[float] = None
    words_per_sec: Optional[float] = None
    speed_used: Optional[float] = None
    delivery: dict = Field(default={}, description="tom/ritmo vindos do Roteirista (ou padrão warm/medium)")
    voice_settings: dict = Field(default={}, description="configuração da ElevenLabs usada de fato")
    attempts: int = 0
    characters_billed: int = 0
    words: list[Word] = []
    beats: list[BeatTiming] = []
    caption_chunks: list[CaptionChunk] = []


class DailyNarration(BaseModel):
    schema_version: str = "1.0"
    agent: str = "narrator"
    date: str
    generated_at: str
    language: str = "en"
    scripts_file: str = Field(description="Caminho do JSON do Roteirista usado")
    mock: bool = False
    voice: dict
    items: list[Narration]
