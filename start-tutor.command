#!/bin/bash
# Double-click this file in Finder to start the coding tutor in your browser.
# Close the Terminal window (or press Ctrl+C in it) to stop the tutor.
cd "$(dirname "$0")" || exit 1

if [ ! -x .venv/bin/streamlit ]; then
    echo "First run: setting up Python packages (one time, about a minute)..."
    /usr/local/bin/python3.10 -m venv .venv || python3 -m venv .venv || exit 1
    .venv/bin/pip install -q -r requirements.txt || exit 1
fi

# Already running? Just open it again instead of starting a second copy.
if curl -s -o /dev/null http://localhost:8501/_stcore/health; then
    open http://localhost:8501
    exit 0
fi

echo "Starting the coding tutor at http://localhost:8501 (close this window to stop it)..."
# Headless skips Streamlit's first-run email prompt; open the browser once the server is up.
(for _ in $(seq 1 30); do
    curl -s -o /dev/null http://localhost:8501/_stcore/health && { open http://localhost:8501; break; }
    sleep 1
done) &
# Listen on this laptop only: the Python track runs submitted code, so the app must never
# be reachable from other machines on the network.
exec .venv/bin/streamlit run app.py --server.port 8501 --server.headless true --server.address 127.0.0.1
