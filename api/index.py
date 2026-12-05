"""
Entry point for Vercel.

Vercel runs Python files inside the api/ folder as serverless functions.
This file just loads our existing FastAPI app so Vercel can serve it.
"""
import sys
from pathlib import Path

# Make the project folder importable, so "from app.main import app" works
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app.main import app  # noqa: E402,F401  (Vercel looks for a variable named "app")