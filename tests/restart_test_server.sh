#!/usr/bin/env bash
# Restarts the scratch test server on port 8766 (never the real data folder).
cd "$(dirname "$0")/.."
powershell -NoProfile -Command "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | Where-Object { \$_.CommandLine -like '*loupe.app --serve 8766*' } | ForEach-Object { Stop-Process -Id \$_.ProcessId -Force }" >/dev/null
sleep 1
LOUPE_DATA="$TEMP/loupe_ui/data" LOUPE_TOKEN=testtoken nohup venv/Scripts/python -m loupe.app --serve 8766 > "$TEMP/loupe_ui/server.log" 2>&1 &
for i in $(seq 1 60); do curl -s "http://127.0.0.1:8766/?t=testtoken" | grep -q "<title>Loupe" && echo "server up" && exit 0; sleep 0.5; done
echo "server did not start"; cat "$TEMP/loupe_ui/server.log"; exit 1
