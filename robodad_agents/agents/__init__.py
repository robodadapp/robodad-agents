from . import companion, fact_shorts, growth_analyst, puzzle_smith, studio

# name -> module with build(), DEFAULT_PROMPT and offline_script()
SINGLE_AGENTS = {
    "fact-shorts": fact_shorts,
    "puzzle-smith": puzzle_smith,
    "growth-analyst": growth_analyst,
}

__all__ = ["companion", "fact_shorts", "growth_analyst", "puzzle_smith", "studio", "SINGLE_AGENTS"]
