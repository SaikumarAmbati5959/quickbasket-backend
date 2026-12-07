# Unified router placeholder.
# The actual mounting is performed in app.main to preserve the existing
# route prefixes of the three original services under /api/v1/{admin|mobile|web}.
from fastapi import APIRouter

router = APIRouter()
