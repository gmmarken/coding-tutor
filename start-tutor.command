#!/bin/bash
# Double-click this file in Finder to start the coding tutor in your browser.
# Close the Terminal window (or press Ctrl+C in it) to stop the tutor.
cd "$(dirname "$0")" || exit 1

if [ ! -x .venv/bin/streamlit ]; then
    echo "First run: setting up Python packages (one time, about a minute)..."
    /usr/local/bin/python3.10 -m venv .venv || python3 -m venv .venv || exit 1
    .venv/bin/pip install -q -r requirements.txt || exit 1
fi

# Always start a fresh copy, so a new key or any other change is picked up. If the tutor
# is already running, stop it first, but only if the process on port 8501 really is this
# tutor (a Streamlit app running from this folder). Anything else on the port is left alone.
pid="$(lsof -nP -iTCP:8501 -sTCP:LISTEN -t 2>/dev/null | head -1)"
if [ -n "$pid" ]; then
    their_dir="$(lsof -a -p "$pid" -d cwd -Fn 2>/dev/null | sed -n 's/^n//p')"
    if [ "$their_dir" = "$(pwd -P)" ] && ps -p "$pid" -o command= | grep -q "streamlit run app.py"; then
        echo "Stopping the copy that's already running, so this start picks up any changes..."
        kill "$pid"
        for _ in $(seq 1 20); do
            kill -0 "$pid" 2>/dev/null || break
            sleep 0.5
        done
        if kill -0 "$pid" 2>/dev/null; then
            echo "The running copy didn't stop. Close its Terminal window, then start again."
            exit 1
        fi
    else
        echo "Port 8501 is being used by another program, not this tutor. Close it, then start again."
        exit 1
    fi
fi

# AI hints: use your own Anthropic API key from the macOS Keychain (never from a file in
# this repo). Store it once with:
#   security add-generic-password -a "$USER" -s coding-tutor-anthropic -w
# A key already in the environment, or an `ant auth login` profile, also works.
if [ -z "$ANTHROPIC_API_KEY" ] && command -v security >/dev/null 2>&1; then
    key="$(security find-generic-password -s coding-tutor-anthropic -w 2>/dev/null)"
    if [ -n "$key" ]; then
        export ANTHROPIC_API_KEY="$key"
    fi
    unset key
fi
if [ -n "$ANTHROPIC_API_KEY" ]; then
    echo "AI hints: on (Anthropic key found; it is not shown or stored anywhere in this folder)"
else
    echo "AI hints: off (no key in the Keychain; hand-written hints will be used). See docs/guide.md, 'AI help: bring your own key'."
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
