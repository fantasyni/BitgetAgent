"""Web image search providers."""

from bitget_agent.tools.web.image_search.google_cse import search_google_cse
from bitget_agent.tools.web.image_search.protocol import ImageHit, ImageSearchProvider

__all__ = ["ImageHit", "ImageSearchProvider", "search_google_cse"]
