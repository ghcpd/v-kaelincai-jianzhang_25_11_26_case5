#!/usr/bin/env bash
# Setup virtualenv and install requirements
python -m venv .venv
source .venv/Scripts/activate;
python -m pip install --upgrade pip;
pip install -r requirements.txt

echo "Environment ready. Activate using: source .venv/Scripts/activate"