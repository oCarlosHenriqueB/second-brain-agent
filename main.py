"""
main.py — TEMPORARY WRAPPER

This file delegates to cli/main.py and will be removed after
end-to-end validation of the new architecture is complete.

Use instead:
    python -m cli.main --file artigo.txt --topic "RAG"
"""

from cli.main import app

if __name__ == "__main__":
    app()
