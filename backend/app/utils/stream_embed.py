"""
app/utils/stream_embed.py
──────────────────────────
Helpers that generate HTML embed snippets for the frontend.
These are returned by the API so the frontend can render live video
without knowing MediaMTX internals.
"""
from __future__ import annotations

from app.core.config import settings


def webrtc_iframe_html(camera_id: int) -> str:
    """
    Lowest latency (~100–300ms).
    MediaMTX serves a built-in WebRTC player page at /:8889/<path>.
    Embed it as a simple iframe – no JS library needed.
    """
    url = (
        f"http://{settings.MEDIAMTX_HOST}:{settings.MEDIAMTX_WEBRTC_PORT}"
        f"/camera_{camera_id}"
    )
    return (
        f'<iframe src="{url}" '
        f'style="width:100%;height:100%;border:0;" '
        f'scrolling="no" allowfullscreen></iframe>'
    )


def hls_video_html(camera_id: int) -> str:
    """
    HLS fallback (~2–5 s latency, broadest browser compatibility).
    Uses hls.js for browsers that don't natively support HLS.
    """
    m3u8 = (
        f"http://{settings.MEDIAMTX_HOST}:{settings.MEDIAMTX_HLS_PORT}"
        f"/camera_{camera_id}/index.m3u8"
    )
    return f"""
<video id="video-{camera_id}" controls autoplay muted style="width:100%;height:100%;">
  <source src="{m3u8}" type="application/x-mpegURL">
</video>
<script src="https://cdn.jsdelivr.net/npm/hls.js@latest"></script>
<script>
  (function() {{
    var video = document.getElementById('video-{camera_id}');
    if (Hls.isSupported()) {{
      var hls = new Hls({{ lowLatencyMode: true, backBufferLength: 0 }});
      hls.loadSource('{m3u8}');
      hls.attachMedia(video);
    }} else if (video.canPlayType('application/vnd.apple.mpegurl')) {{
      video.src = '{m3u8}';  // Safari native HLS
    }}
  }})();
</script>"""


def stream_info_json(camera_id: int, stream_type: str) -> dict:
    """
    JSON payload for frontend to build its own player.
    The recommended field tells the frontend which URL to use.
    """
    from app.services.mediamtx_service import get_stream_urls
    return get_stream_urls(camera_id, stream_type)
