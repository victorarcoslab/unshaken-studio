"""Cliente mínimo da ElevenLabs (TTS com timestamps). Cada chamada de TTS gasta créditos."""
from __future__ import annotations
import base64, requests
import config as C


class ElevenError(RuntimeError):
    pass


def _headers():
    key = C.api_key()
    h = {"Content-Type": "application/json"}
    if key:
        h["xi-api-key"] = key
    # sem variável: assume que a chave é injetada como "Network secret" do ambiente na nuvem
    return h


def tts_with_timestamps(text: str, speed: float, output_format: str, settings: dict | None = None) -> tuple[bytes, dict]:
    settings = {**(settings or C.VOICE_SETTINGS), "speed": speed}
    if C.ENGINE == "v3":
        settings = {"stability": C.V3_STABILITY, "similarity_boost": settings["similarity_boost"], "speed": speed}
    body = {"text": text, "model_id": C.MODEL_ID, "voice_settings": settings, "seed": C.SEED}
    if C.ENGINE == "v2":
        body["apply_text_normalization"] = "auto"
    url = f"{C.API_BASE}/v1/text-to-speech/{C.VOICE_ID}/with-timestamps"
    r = requests.post(url, params={"output_format": output_format}, json=body, headers=_headers(), timeout=180)
    if r.status_code != 200:
        raise ElevenError(f"HTTP {r.status_code}: {r.text[:300]}")
    data = r.json()
    audio = base64.b64decode(data.pop("audio_base64"))
    return audio, data   # data = {alignment, normalized_alignment}


def list_voices() -> list[dict]:
    r = requests.get(f"{C.API_BASE}/v2/voices", params={"page_size": 100}, headers=_headers(), timeout=60)
    if r.status_code != 200:
        raise ElevenError(f"HTTP {r.status_code}: {r.text[:300]}")
    return r.json().get("voices", [])
