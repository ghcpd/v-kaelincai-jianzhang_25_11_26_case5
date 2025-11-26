#!/usr/bin/env bash
# Setup script to create virtual environment and install dependencies.
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt

# Note: On Windows, run 'venv\Scripts\activate' instead of 'source'.
