"""Les tests ne rédigent jamais d actualités (pas d appel à un LLM) : voir Game/news.py."""
import os

os.environ.setdefault("NEWS_MODE", "off")
