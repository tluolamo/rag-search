"""Status endpoint handlers."""

from typing import Any

from fastapi.responses import HTMLResponse
from sqlalchemy import tuple_

from .crawl_log import AGENT_NAME_MAP
from .db import get_session
from .models import CrawlLog, CrawlPageStat


def get_status_data(limit: int = 200) -> dict[str, Any]:
    """Get crawl status data."""
    db = get_session()
    try:
        rows = db.query(CrawlLog).order_by(CrawlLog.finished_at.desc()).limit(max(1, min(limit, 500))).all()
        # Fetch stats for these URLs
        url_keys = {(r.agent_id, r.url) for r in rows}
        stats_rows = (
            db.query(CrawlPageStat).filter(tuple_(CrawlPageStat.agent_id, CrawlPageStat.url).in_(list(url_keys))).all()
        )
        stats_map = {(s.agent_id, s.url): s for s in stats_rows}

        data = []
        for r in rows:
            st = stats_map.get((r.agent_id, r.url))
            data.append(
                {
                    "agent_id": r.agent_id,
                    "agent_name": getattr(r, "agent_name", None) or AGENT_NAME_MAP.get(r.agent_id),
                    "url": r.url,
                    "status": r.status,
                    "title": (st.title if st else r.title) or "",
                    "finished_at": r.finished_at.isoformat() if r.finished_at else None,
                    "pages": r.pages,
                    "chunks": r.chunks,
                    "is_listing": bool(st.is_listing) if st else None,
                    "links_found": st.links_found if st else None,
                    "valid_links": st.valid_links if st else None,
                    "chunks_total": st.chunks_total if st else None,
                    "chunks_stored": st.chunks_stored if st else None,
                    "chunk_len_min": st.chunk_len_min if st else None,
                    "chunk_len_max": st.chunk_len_max if st else None,
                }
            )
        return {"success": True, "data": data}
    finally:
        db.close()


def build_status_html(data: list[dict[str, Any]]) -> str:
    """Build HTML status page."""
    html = [
        "<html><head><title>Crawler Status</title>",
        "<style>body{font-family:sans-serif;padding:16px} table{border-collapse:collapse;width:100%}</style>",
        "<style>th,td{border:1px}</style>",
        "</head><body>",
        "<h1>Crawler Status</h1>",
        "<p>Recent crawls (most recent first). Limit configurable via ?limit=. Includes listing, links, chunks.</p>",
        "<table>",
        "<tr><th>Finished</th><th>Agent</th><th>URL</th><th>Title</th><th>Status</th>"
        "<th>Listing?</th><th>Links</th><th>Valid</th><th>Total</th><th>Stored</th><th>Min</th><th>Max</th></tr>",
    ]
    html.extend(
        "<tr>"
        f"<td>{r.get('finished_at', '')}</td>"
        f"<td>{r.get('agent_name') or r.get('agent_id', '')}</td>"
        f"<td>{r.get('url', '')}</td>"
        f"<td>{(r.get('title') or '')}</td>"
        f"<td>{r.get('status', '')}</td>"
        f"<td>{'Yes' if r.get('is_listing') else ('No' if r.get('is_listing') is not None else '')}</td>"
        f"<td>{r.get('links_found', '') or ''}</td>"
        f"<td>{r.get('valid_links', '') or ''}</td>"
        f"<td>{r.get('chunks_total', '') or ''}</td>"
        f"<td>{r.get('chunks_stored', '') or ''}</td>"
        f"<td>{r.get('chunk_len_min', '') or ''}</td>"
        f"<td>{r.get('chunk_len_max', '') or ''}</td>"
        "</tr>"
        for r in data
    )
    html.extend(["</table>", "</body></html>"])
    return "".join(html)


def get_status_json_response(limit: int = 200) -> dict[str, Any]:
    """Get status as JSON."""
    return get_status_data(limit)


def get_status_html_response(limit: int = 200) -> HTMLResponse:
    """Get status as HTML."""
    js = get_status_data(limit)
    rows = js.get("data", [])
    html = build_status_html(rows)
    return HTMLResponse(html)
