# The hosted demo, for a container host (Railway). Same app as render.yaml.
#
# The recogniser model is downloaded at build time into HF_HOME so a cold start
# does not pay for it: the container boots with the model already on disk.
FROM python:3.12-slim

# ctranslate2 (faster-whisper's runtime) needs libgomp at run time.
RUN apt-get update \
 && apt-get install -y --no-install-recommends libgomp1 \
 && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY . /app

# server + stt extras only: no dev, no cloud keys, no piper.
RUN pip install --no-cache-dir -e ".[server,stt]"

ENV HF_HOME=/models \
    HF_HUB_DISABLE_IMPLICIT_TOKEN=1 \
    REDWATER_STT=local \
    REDWATER_STT_MODEL=tiny.en \
    REDWATER_LLM=rules \
    REDWATER_TTS=browser \
    PYTHONUNBUFFERED=1

# Bake tiny.en into the image so the first request after a deploy is not the
# first time the model is read from disk.
RUN python -c "from faster_whisper import WhisperModel; WhisperModel('tiny.en', device='cpu', compute_type='int8')"

EXPOSE 8080
CMD ["python", "-m", "redwater.demo", "--site", "showcase"]
