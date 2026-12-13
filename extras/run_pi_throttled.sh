# inside container: native-arch stand-in for a Pi 5, CPU-throttled from outside
cp -r /src /work && cd /work && rm -rf .git graphify-out
python -m venv /v && . /v/bin/activate
pip install -q -e ".[server,stt]" 2>&1 | tail -1
REDWATER_HOST=0.0.0.0 REDWATER_PORT=8766 exec python -m redwater
