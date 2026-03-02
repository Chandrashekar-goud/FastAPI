"""
__main__.py — Entry point for `python -m grainger_poc`
"""

import uvicorn

uvicorn.run("grainger_poc:app", host="0.0.0.0", port=8000, reload=True)
