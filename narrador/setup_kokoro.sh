#!/bin/bash
# Instala a voz grátis do Narrador (Kokoro-82M) num venv Python 3.12 e baixa o modelo.
# Idempotente. Usado também como setup script do ambiente na nuvem.
V=${KOKORO_VENV:-/root/.venvs/kokoro}
UV=$(command -v uv || echo /root/.local/bin/uv)
if [ ! -x "$V/bin/python" ]; then
  "$UV" venv -q -p /usr/bin/python3.12 "$V"
  VIRTUAL_ENV="$V" "$UV" pip install -q "kokoro>=0.9.4" soundfile \
    "en_core_web_sm@https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl"
fi
HF_HUB_DISABLE_XET=1 "$V/bin/python" -c "from kokoro import KPipeline; p=KPipeline(lang_code='a', repo_id='hexgrad/Kokoro-82M'); [r for r in p('Ready.', voice='am_michael')]" >/dev/null 2>&1 || echo "kokoro: aquecimento falhou"
