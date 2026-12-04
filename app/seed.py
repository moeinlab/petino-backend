"""Backward-compatible entry point for the Phase 1 demo seed."""

import asyncio
from scripts.seed import seed


if __name__ == "__main__":
    asyncio.run(seed())
