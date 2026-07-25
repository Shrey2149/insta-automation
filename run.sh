#!/bin/bash
# Launch the Reel Machine control panel, then open it in your browser.
cd "$(dirname "$0")"
echo "Starting control panel at http://localhost:5001 ..."
( sleep 2; open http://localhost:5001 ) &
exec ./venv/bin/python app.py
