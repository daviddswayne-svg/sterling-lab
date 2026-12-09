"""
ESC Family History Chat — Streamlit frontend for natural language database queries
Connects to ESC API running on Mac Studio M3 via SSH tunnel
"""

import streamlit as st
import streamlit.components.v1 as components
import requests
import uuid
import json
import os
import re
from concurrent.futures import ThreadPoolExecutor
from io import BytesIO
from pathlib import Path

# === CONFIGURATION ===
ESC_API_URL = os.getenv("ESC_API_URL", "http://localhost:8002")
# ESC_MAP_URL: browser-accessible base URL for the map endpoint.
# Locally this equals ESC_API_URL. When deployed, set this env var to the
# public-facing URL where /map/{id} is reachable from the user's browser.
ESC_MAP_URL = os.getenv("ESC_MAP_URL", ESC_API_URL)
REQUEST_TIMEOUT = 600
# Every call to the backend goes through this session so it carries the shared key
# (X-ESC-Key, set from the ESC_API_KEY env var in Coolify). Without the env var no
# header is sent - which the backend accepts until its own key is configured.
_api = requests.Session()
if os.getenv("ESC_API_KEY"):
    _api.headers["X-ESC-Key"] = os.getenv("ESC_API_KEY")  # seconds — Qwen queries typically take 60-200s; 600s safety net

# === STREAMLIT UI ===
st.set_page_config(
    page_title="Family History Explorer - Swayne Systems",
    page_icon="📷",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS (matching existing theme)
st.markdown("""
<style>
    /* Dark theme base */
    .stApp {
        background: linear-gradient(180deg, #0f1419 0%, #1a1f2e 100%);
    }

    /* Chat messages */
    .stChatMessage {
        background: rgba(255, 255, 255, 0.02) !important;
        border: 1px solid rgba(255, 255, 255, 0.05) !important;
        border-radius: 16px !important;
        padding: 1.5rem !important;
        margin-bottom: 1rem !important;
    }

    .stChatMessage, .stChatMessage div, .stChatMessage p, .stChatMessage span {
        color: #ffffff !important;
    }

    /* SQL trace cards */
    .sql-trace {
        background: rgba(99, 102, 241, 0.1);
        border: 1px solid rgba(99, 102, 241, 0.3);
        border-radius: 12px;
        padding: 1rem;
        margin: 0.5rem 0;
    }

    /* Sidebar */
    [data-testid="stSidebar"] {
        background: #1a1f2e !important;
    }

    /* Narrower sidebar (Streamlit's default is ~300px); only while open, so collapsing still works */
    section[data-testid="stSidebar"][aria-expanded="true"] {
        width: 250px !important;
        min-width: 250px !important;
        max-width: 250px !important;
    }

    [data-testid="stSidebar"] * {
        color: #ffffff !important;
    }

    /* Buttons */
    .stButton > button {
        background: linear-gradient(135deg, #4f46e5, #7c3aed) !important;
        color: #ffffff !important;
        border: none !important;
        border-radius: 12px !important;
        padding: 0.6rem 1rem !important;
        font-weight: 600 !important;
    }

    .stButton > button:hover {
        transform: translateY(-2px);
        box-shadow: 0 6px 20px rgba(99, 102, 241, 0.5);
    }

    /* Speaker label on each chat bubble */
    .esc-who {
        font-size: 0.85rem;
        font-weight: 700;
        letter-spacing: 0.04em;
        text-transform: uppercase;
        color: #a5b4fc;
        margin-bottom: 0.15rem;
    }

    /* The question box: labelled "Chat" and outlined so it's obvious where to type */
    .esc-chat-label {
        font-size: 1.35rem;
        font-weight: 700;
        margin: 0.4rem 0 0.1rem 0;
    }
    .esc-chat-help {
        font-size: 1rem;
        color: #cbd5e1;
        margin-bottom: 0.5rem;
    }
    .st-key-esc_chat_box [data-testid="stChatInput"] {
        border: 2px solid #818cf8 !important;
        border-radius: 12px !important;
        box-shadow: 0 0 0 3px rgba(129, 140, 248, 0.15);
    }
    .st-key-esc_chat_box textarea {
        font-size: 1.05rem !important;
    }

    /* Choice buttons (which person / pick another / trips): an even grid of
       outlined cards - as many columns as fit, one column on a phone */
    [class*="st-key-chips_"] {
        display: grid !important;
        grid-template-columns: repeat(auto-fill, minmax(260px, 1fr));
        gap: 0.5rem !important;
        align-items: stretch;
    }
    [class*="st-key-chips_"] > div,
    [class*="st-key-chips_"] .stButton {
        width: 100% !important;
        height: 100%;
    }
    [class*="st-key-chips_"] .stButton > button {
        background: rgba(99, 102, 241, 0.08) !important;
        border: 1px solid rgba(129, 140, 248, 0.55) !important;
        border-radius: 10px !important;
        padding: 0.5rem 2rem 0.5rem 0.8rem !important;
        font-weight: 500 !important;
        width: 100% !important;
        height: 100%;
        min-height: 2.9rem;
        justify-content: flex-start !important;
        text-align: left !important;
        position: relative;
        cursor: pointer;
        transition: background 0.15s, border-color 0.15s, transform 0.15s;
    }
    [class*="st-key-chips_"] .stButton > button > div,
    [class*="st-key-chips_"] .stButton > button [data-testid="stMarkdownContainer"] {
        width: 100%;
        justify-content: flex-start !important;
        text-align: left !important;
    }
    [class*="st-key-chips_"] .stButton > button p {
        text-align: left !important;
        font-size: 0.95rem !important;
        line-height: 1.35 !important;
        margin: 0 !important;
    }
    [class*="st-key-chips_"] .stButton > button p span {
        font-size: 0.8rem;
        font-weight: 400;
    }
    [class*="st-key-chips_"] .stButton > button::after {
        content: "›";
        position: absolute;
        right: 0.8rem;
        top: 50%;
        transform: translateY(-50%);
        font-size: 1.3rem;
        color: #a5b4fc;
    }
    [class*="st-key-chips_"] .stButton > button:hover {
        background: rgba(99, 102, 241, 0.28) !important;
        border-color: #a5b4fc !important;
        transform: translateY(-1px);
        box-shadow: 0 4px 14px rgba(99, 102, 241, 0.35);
    }

    /* Expander for SQL trace */
    .stExpander {
        background: rgba(99, 102, 241, 0.05) !important;
        border: 1px solid rgba(99, 102, 241, 0.2) !important;
        border-radius: 12px !important;
    }

    .stExpander div, .stExpander p, .stExpander span {
        color: #ffffff !important;
    }

    /* Image grid */
    .image-grid-label {
        color: rgba(255,255,255,0.45);
        font-size: 0.75rem;
        margin-top: 0.75rem;
        margin-bottom: 0.4rem;
    }
    .image-caption {
        color: rgba(255,255,255,0.55);
        font-size: 0.72rem;
        text-align: center;
        margin-top: 0.2rem;
        white-space: nowrap;
        overflow: hidden;
        text-overflow: ellipsis;
    }
</style>
""", unsafe_allow_html=True)


@st.cache_data(ttl=3600, show_spinner=False)
def fetch_thumbnail(image_id: int) -> bytes | None:
    """Fetch a thumbnail (400px). Cached so reruns on Load More don't re-fetch."""
    try:
        r = _api.get(f"{ESC_API_URL}/image/{image_id}", params={"size": "thumb", "mark": 1}, timeout=10)
        if r.status_code == 200:
            return r.content
    except Exception:
        pass
    return None


@st.cache_data(ttl=3600, show_spinner=False)
def fetch_large_image(image_id: int) -> bytes | None:
    """Fetch a large (1200px) version — only when a full-size button is clicked."""
    try:
        r = _api.get(f"{ESC_API_URL}/image/{image_id}", params={"size": "large"}, timeout=20)
        if r.status_code == 200:
            return r.content
    except Exception:
        pass
    return None


@st.cache_data(ttl=3600, show_spinner=False)
def _fetch_image_meta_cached(image_id: int) -> dict:
    """Raises on failure, so st.cache_data never caches a miss."""
    r = _api.get(f"{ESC_API_URL}/image/{image_id}/meta", timeout=15)
    r.raise_for_status()
    return r.json()


def fetch_image_meta(image_id: int) -> dict | None:
    """Photo details for the 🔍 panel. Cached so Load More is instant. A failed or
    slow fetch is NOT cached (it used to cache None for an hour, which left the
    🔍 panel empty and 📍 disabled on some photos - Dad's email 2026-12-01);
    it is tried again, and again on the next rerun."""
    for _ in range(2):
        try:
            return _fetch_image_meta_cached(image_id)
        except Exception:
            continue
    return None


@st.cache_data(ttl=3600, show_spinner=False)
def _fetch_trip_info_cached(trip_id: int) -> dict:
    r = _api.get(f"{ESC_API_URL}/trip/{trip_id}/info", timeout=15)
    r.raise_for_status()
    return r.json()


def fetch_trip_info(trip_id: int | None) -> dict | None:
    """Trip facts for a photo's Trip tab: dates, members, miles, gain, journal."""
    if not trip_id:
        return None
    try:
        return _fetch_trip_info_cached(int(trip_id))
    except Exception:
        return None


def _prefetch_images(ids: list[int], thumbs: bool = True, metas: bool = True):
    """Warm the image caches in PARALLEL before a gallery renders.

    The render loops call fetch_thumbnail / fetch_image_meta
    one image at a time — dozens of sequential round-trips through the SSH
    tunnel per page. Fetching concurrently makes renders ~10x faster;
    st.cache_data then serves the render-loop calls instantly.
    (The 🔍 popover shows info only — no full-size image fetches.)"""
    ids = [i for i in ids if i is not None]
    if not ids:
        return
    tasks = []
    if thumbs:
        tasks += [(fetch_thumbnail, i) for i in ids]
    if metas:
        tasks += [(fetch_image_meta, i) for i in ids]
    if not tasks:
        return
    try:
        # Propagate Streamlit's script-run context into worker threads so the
        # cached fetchers run cleanly (avoids missing-ScriptRunContext warnings).
        from streamlit.runtime.scriptrunner import add_script_run_ctx, get_script_run_ctx
        ctx = get_script_run_ctx()
        init = (lambda: add_script_run_ctx(ctx=ctx)) if ctx else None
    except Exception:
        init = None
    with ThreadPoolExecutor(max_workers=12, initializer=init) as ex:
        list(ex.map(lambda t: t[0](t[1]), tasks))
        if metas:   # each photo's trip, once per trip (for the Trip tab)
            trips = {(fetch_image_meta(i) or {}).get("trip_id") for i in ids} - {None}
            list(ex.map(fetch_trip_info, trips))


def _photo_caption(meta: dict | None, img_id: int) -> str:
    """Build a short 1-line caption: filename + year."""
    if not meta:
        return f"ID {img_id}"
    name = meta.get("filename") or f"ID {img_id}"
    date = meta.get("date") or ""
    year = ""
    if len(date) >= 8:
        yr = int(date[6:8])
        year = f"  {'20' if yr <= 26 else '19'}{yr:02d}"
    return f"{name}{year}"


def _queue_question(prompt: str, display: str, mode: str):
    """Button callback inside a photo's 🔍 panel: ask a fixed question (answered
    straight from the database) in the given mode - e.g. open a trip's journal
    from the Photos page. main() picks it up on the rerun."""
    st.session_state.queued_question = (prompt, display, mode)


def _photo_tab(meta: dict):
    """Dad's list (email 2026-12-01), in his order."""
    parts = []
    def add(label, value):
        if value:
            parts.append(f"**{label}:** {value}")
    add("File", meta.get("filename"))
    add("Collection", meta.get("collection"))
    add("Photographer", meta.get("photographer"))
    add("Trip", meta.get("trip"))
    add("Date taken", meta.get("date_taken"))
    add("Subject", meta.get("subject"))
    people = meta.get("people_detail")
    if people is None:   # older backend: names only
        people = [{"name": p} for p in (meta.get("people") or []) if p]
    if people:
        add("People", "; ".join(
            f"{n}. {p['name']}" + (f" ({p['quality']})" if p.get("quality") else "")
            for n, p in enumerate(people, 1)))
    vp = meta.get("viewpoint")
    if vp:
        bits = [f"{vp['lat']:.5f}, {vp['lon']:.5f}"]
        if vp.get("elevation_ft"):
            bits.append(f"{vp['elevation_ft']:,} ft")
        if vp.get("where"):
            bits.append(vp["where"])
        add("Viewpoint", " · ".join(bits))
    loc = meta.get("location")
    if loc:
        add("Location", loc["name"] + (f" ({loc['type']})" if loc.get("type") else "")
            + (f" — {loc['proximity']}" if loc.get("proximity") else ""))
    if parts:
        st.markdown("  \n".join(parts))
    feats = [f for f in (meta.get("features") or []) if f.get("name")]
    if feats:
        lines = []
        for n, f in enumerate(feats, 1):
            line = f"{n}. {f['name']}"
            if f.get("type"):
                line += f" ({f['type']})"
            if f.get("view"):
                line += f" — {f['view']}"
            if f.get("distance"):
                line += f" — {f['distance']} {f['compass']} ({f['bearing']}°)"
            lines.append(line)
        st.markdown("**Features** (left to right):\n\n" + "\n".join(lines))
    parts = []
    add("Direction", meta.get("direction"))
    species = meta.get("species") or []
    if species:
        names = []
        for sp in species:
            common, sci = sp.get("common"), sp.get("scientific")
            names.append(f"{common} (*{sci}*)" if common and sci else (f"*{sci}*" if sci else common))
        add("Species", ", ".join(names))
    add("Rock", ", ".join(r for r in (meta.get("rocks") or []) if r))
    add("Region", meta.get("admin_region"))
    add("Quality", meta.get("quality"))
    if parts:
        st.markdown("  \n".join(parts))


def _trip_tab(meta: dict, key: str):
    trip_id = meta.get("trip_id")
    info = fetch_trip_info(trip_id)
    if not trip_id:
        st.caption("This photo isn't linked to a trip.")
        return
    if not info:
        st.caption("Trip details couldn't be loaded - try again in a moment.")
        return
    lines = [f"**{info['trip']}**"]
    if info.get("start"):
        lines.append(info["start"] if not info.get("end") or info["end"] == info["start"]
                     else f"{info['start']} – {info['end']}")
    if info.get("members"):
        lines.append("**Trip members:** " + ", ".join(
            m["name"] + (f" ({m['role'].replace('Trip ', '')})" if m.get("role") else "")
            for m in info["members"]))
    if info.get("miles") or info.get("ascended_ft"):
        dist = []
        if info.get("miles"):
            dist.append(f"{info['miles']:,} miles")
        if info.get("ascended_ft"):
            dist.append(f"{info['ascended_ft']:,} ft up")
        if info.get("descended_ft"):
            dist.append(f"{info['descended_ft']:,} ft down")
        lines.append("**Distance traveled:** " + " · ".join(dist))
    if info.get("photos"):
        lines.append(f"**Photos:** {info['photos']:,}")
    st.markdown("  \n".join(lines))
    busy = bool(st.session_state.get("pending_prompt"))
    short = info["trip"].split("-", 1)[-1]
    if info.get("has_journal"):
        st.button("📖 Read the trip journal", key=f"{key}_journal", width="stretch", disabled=busy,
                  on_click=_queue_question,
                  args=(f"open journal trip {trip_id}", f"📖 Journal: {short}", "journals"))
    if info.get("photos"):
        st.button(f"📷 All {info['photos']:,} photos from this trip", key=f"{key}_tphotos",
                  width="stretch", disabled=busy, on_click=_queue_question,
                  args=(f"show photos from trip {trip_id}", f"📷 Photos: {short}", "photos"))
    if trip_id in _replay_trip_ids():
        m_col, t_col = st.columns(2)
        m_col.link_button("🗺️ Trip map", f"{ESC_MAP_URL}/map/{trip_id}", width="stretch")
        t_col.link_button("▶ Play trip", f"{ESC_MAP_URL}/map3d/{trip_id}/replay", width="stretch")
    else:
        st.link_button("🗺️ Trip map", f"{ESC_MAP_URL}/map/{trip_id}", width="stretch")


def _file_tab(meta: dict):
    rows = meta.get("file") or []
    if not rows:
        st.caption("No file details available (the file may not be on disk).")
        return
    st.markdown("  \n".join(f"**{r['label']}:** {r['value']}" for r in rows))


def _photo_meta_markdown(meta: dict | None, key: str = "meta"):
    """The 🔍 panel: Photo / Trip / File tabs."""
    if not meta:
        st.caption("Photo details couldn't be loaded just now. Close this and click 🔍 again.")
        return
    photo_tab, trip_tab, file_tab = st.tabs(["Photo", "Trip", "File"])
    with photo_tab:
        _photo_tab(meta)
    with trip_tab:
        _trip_tab(meta, key)
    with file_tab:
        _file_tab(meta)


@st.dialog("Photo", width="large")
def _show_full_photo(img_id: int, caption: str):
    """Full-size photo in a modal — fetched only when the ⛶ button is clicked."""
    with st.spinner("Loading full size…"):
        large = fetch_large_image(img_id)
    if large is not None:
        st.image(large, caption=caption, use_container_width=True)
    else:
        st.caption("Full-size image unavailable")


@st.dialog("Video", width="large")
def _show_video(img_id: int, caption: str):
    """A trip video. The browser streams it straight from the API, using the family sign-in cookie."""
    st.video(f"{ESC_MAP_URL}/image/{img_id}/video", autoplay=True)
    st.caption(caption)


@st.dialog("Approximate photo location", width="large")
def _show_photo_map(lat: float, lon: float, caption: str,
                    place: str | None = None, proximity: str | None = None):
    """Leaflet map (Street / Topo / Satellite) pinned at the photo's recorded
    coordinates. These are NOT GPS: they are the location of a place tagged on
    the photo, with an estimate of how far away the camera was."""
    if place and place.startswith("viewpoint:"):
        st.markdown(place.split(":", 1)[1])
    elif place:
        away = f" — camera {proximity} away" if proximity else ""
        st.markdown(f"Pin is at **{place}**, a place tagged on this photo{away}. "
                    "Not an exact GPS position.")
    else:
        st.markdown("Approximate location recorded for this photo. Not an exact GPS position.")
    components.html(f"""
<link rel="stylesheet" href="https://unpkg.com/leaflet@1.9.4/dist/leaflet.css">
<script src="https://unpkg.com/leaflet@1.9.4/dist/leaflet.js"></script>
<div id="map" style="height:430px;border-radius:8px"></div>
<script>
const map = L.map('map').setView([{lat}, {lon}], 13);
const street = L.tileLayer('https://{{s}}.tile.openstreetmap.org/{{z}}/{{x}}/{{y}}.png', {{
  maxZoom: 19, attribution: '© OpenStreetMap'}});
const topo = L.tileLayer('https://{{s}}.tile.opentopomap.org/{{z}}/{{x}}/{{y}}.png', {{
  maxZoom: 17, attribution: '© OpenTopoMap (CC-BY-SA), © OpenStreetMap'}});
const sat = L.tileLayer('https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{{z}}/{{y}}/{{x}}', {{
  maxZoom: 19, attribution: 'Imagery © Esri'}});
topo.addTo(map);
L.control.layers({{"Topo": topo, "Street": street, "Satellite": sat}}).addTo(map);
L.marker([{lat}, {lon}]).addTo(map);
</script>""", height=440)
    st.caption(f"{caption} — pin at {lat:.5f}, {lon:.5f}")
    g_col, c_col = st.columns(2)
    g_col.link_button("Open in Google Maps", f"https://www.google.com/maps?q={lat},{lon}",
                      use_container_width=True)
    c_col.link_button("Open in CalTopo", f"https://caltopo.com/map.html#ll={lat},{lon}&z=14&b=mbt",
                      use_container_width=True)


def _photo_buttons(img_id: int, meta: dict | None, caption: str, key: str):
    """Buttons under a thumbnail: 🔍 = info popover, ⛶ = full-size photo (▶ = play, for a video),
    📍 = map of where it was taken (disabled when no coordinates are recorded)."""
    info_col, full_col, map_col = st.columns(3, gap="small")
    with info_col:
        with st.popover("🔍", use_container_width=True, help="Photo info"):
            _photo_meta_markdown(meta, key=f"info_{key}")
    with full_col:
        if (meta or {}).get("video"):
            if st.button("▶", key=key, type="primary", use_container_width=True, help="Play video"):
                _show_video(img_id, caption)
        elif st.button("⛶", key=key, use_container_width=True, help="Full size"):
            _show_full_photo(img_id, caption)
    with map_col:
        lat, lon = (meta or {}).get("lat"), (meta or {}).get("lon")
        has_coords = lat is not None and lon is not None
        if st.button("📍", key=f"map_{key}", use_container_width=True, disabled=not has_coords,
                     help="Approximate location on a map" if has_coords else "No location recorded"):
            vp, loc = meta.get("viewpoint") or {}, meta.get("location") or {}
            place = meta.get("coord_place")
            if vp and not place:   # Dad's recorded viewpoint (not a tagged place)
                where = " · ".join(x for x in (f"{vp['elevation_ft']:,} ft" if vp.get("elevation_ft") else "",
                                               vp.get("where") or "") if x)
                near = (f" Nearest named place: **{loc['name']}**"
                        + (f" ({loc['proximity']})" if loc.get("proximity") else "") + ".") if loc else ""
                place = (f"viewpoint:Pin is at the **viewpoint** recorded for this photo"
                         + (f" ({where})" if where else "") + f".{near}")
            _show_photo_map(lat, lon, caption, place, meta.get("coord_proximity"))


def render_photo_browser(image_data: list[dict], msg_idx: int,
                         label: str = None, expanded: bool = True):
    """The results' videos (if any) in their own section on top, then the photos."""
    videos = [d for d in image_data if d.get("video")]
    photos = [d for d in image_data if not d.get("video")]
    if videos:
        _render_media_grid(videos, f"{msg_idx}_v", f"🎬 Videos — {len(videos)}", expanded,
                           first=8 if photos else 24, noun="videos")
    if photos:
        _render_media_grid(photos, f"{msg_idx}", label or f"📷 Photos — {len(photos)} found", expanded)


def _render_media_grid(image_data: list[dict], msg_idx: str, expander_label: str, expanded: bool,
                       first: int = 25, noun: str = "images"):
    """Lazy-loading gallery: 4-column thumbnail grid, 25 at a time. Skips off-disk images."""
    count_key = f"shown_{msg_idx}"
    if count_key not in st.session_state:
        st.session_state[count_key] = first

    total = len(image_data)
    shown = min(st.session_state[count_key], total)

    COLS = 4
    with st.expander(expander_label, expanded=expanded):
        _prefetch_images([item["id"] for item in image_data[:shown]])   # thumbs + meta only
        rendered = 0
        grid_cols = None
        for item in image_data[:shown]:
            img_id = item["id"]
            thumb = fetch_thumbnail(img_id)
            if thumb is None:
                continue  # skip images not on disk
            meta = fetch_image_meta(img_id)
            if rendered % COLS == 0:
                grid_cols = st.columns(COLS)
            with grid_cols[rendered % COLS]:
                st.image(thumb, use_container_width=True)
                caption = _photo_caption(meta, img_id)
                _photo_buttons(img_id, meta, caption, key=f"full_{msg_idx}_{rendered}_{img_id}")
                st.caption(caption)
            rendered += 1

        if rendered == 0:
            st.caption(f"No {noun} found on disk for this query.")
        else:
            st.caption(f"Showing {rendered} of {total}")

        if shown < total:
            remaining = total - shown
            if st.button(f"Load {min(25, remaining)} more ({remaining} remaining)", key=f"load_more_{msg_idx}"):
                st.session_state[count_key] = shown + 25
                st.rerun()


# ── Mike's Journal Magazine ──────────────────────────────────────────────────

_MONTHS_CLIENT = {
    'january': '01', 'february': '02', 'march': '03', 'april': '04',
    'may': '05', 'june': '06', 'july': '07', 'august': '08',
    'september': '09', 'october': '10', 'november': '11', 'december': '12',
}

_DAY_HDR = re.compile(
    r'^(?:'
    # Format A: weekday prefix — "Monday, March 4, 2012 Location"
    r'(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday)'
    r'(?:/(?:Monday|Tuesday|Wednesday|Thursday|Friday|Saturday|Sunday))?'
    r'[,\s]+'
    r'|'
    # Format B: month-first with dash — "July 15 – Location" or "July 15 - Location"
    r'(?=(?:January|February|March|April|May|June|July|August|'
    r'September|October|November|December)\s+\d{1,2}\s*[\u2013\u2014\-])'
    r')'
    r'(January|February|March|April|May|June|July|August|September|October|November|December)'
    r'\s+(\d{1,2})(?:/\d{1,2})?'
    r'(?:[,\s]+(\d{4}))?',
    re.IGNORECASE,
)


def _render_inline_photos(ids: list[int], key_prefix: str = "jnl"):
    """Render 1-3 photos centered inline between journal paragraphs."""
    _prefetch_images(ids)
    available = []
    for img_id in ids:
        thumb = fetch_thumbnail(img_id)
        if thumb:
            available.append((img_id, thumb))
        if len(available) == 3:
            break
    if not available:
        return
    n = len(available)
    if n == 1:
        cols = st.columns([2, 3, 2])
        photo_cols = [cols[1]]
    elif n == 2:
        cols = st.columns([1, 3, 3, 1])
        photo_cols = [cols[1], cols[2]]
    else:
        cols = st.columns([1, 2, 2, 2, 1])
        photo_cols = [cols[1], cols[2], cols[3]]
    for (img_id, thumb), col in zip(available, photo_cols):
        with col:
            meta = fetch_image_meta(img_id)
            st.image(thumb, use_container_width=True)
            caption = _photo_caption(meta, img_id)
            _photo_buttons(img_id, meta, caption, key=f"{key_prefix}_{img_id}")
            st.caption(caption)


def render_journal_magazine(response: str, day_photos: list[dict],
                             all_image_data: list[dict], msg_idx: int):
    """Render a journal as Mike's Journal Magazine — day sections with inline photos."""
    photos_by_date = {d["date"]: d["ids"] for d in day_photos}

    # Split header block (# title + metadata) from journal body at the --- divider
    if "\n---\n\n" in response:
        header_part, body = response.split("\n---\n\n", 1)
        st.markdown(header_part + "\n\n---")
    else:
        body = response

    # Split body into per-day sections
    lines = body.split('\n')
    sections: list[tuple] = []  # (header_line | None, date_key | None, body_text)
    cur_header: str | None = None
    cur_date: str | None = None
    cur_lines: list[str] = []

    for line in lines:
        m = _DAY_HDR.match(line.strip())
        if m and line.strip():
            # Save previous section
            sections.append((cur_header, cur_date, '\n'.join(cur_lines).strip()))
            cur_header = line.strip()
            month_name, day_str, year_str = m.group(1), m.group(2), m.group(3)
            month = _MONTHS_CLIENT[month_name.lower()]
            day = int(day_str)
            if year_str:
                yr = int(year_str) % 100
                cur_date = f"{month}/{day:02d}/{yr:02d}"
            else:
                # No year in header — find matching key from backend day_photos by MM/DD
                md_prefix = f"{month}/{day:02d}/"
                cur_date = next((k for k in photos_by_date if k.startswith(md_prefix)), None)
            cur_lines = []
        else:
            cur_lines.append(line)
    sections.append((cur_header, cur_date, '\n'.join(cur_lines).strip()))

    # Render each day section
    has_sections = any(hdr for hdr, _, _ in sections)
    if not has_sections:
        # No parseable day headers — just show body text
        st.markdown(body)
    else:
        rendered_dates: set[str] = set()
        for header, date_key, text in sections:
            # Skip location-log entries: header with no body text.
            # Some journals have per-location lines (e.g. "Sunday, March 4 Wanganella Cove")
            # with no prose — these would otherwise create 100+ duplicate photo blocks.
            if header and not text:
                continue
            if header:
                st.markdown(f"**{header}**")
            if text:
                st.markdown(text)
            # Only show photos once per date (backend may have multiple headers/same date)
            if date_key and date_key in photos_by_date and date_key not in rendered_dates:
                _render_inline_photos(photos_by_date[date_key],
                                      key_prefix=f"jnl_{msg_idx}_{date_key}")
                rendered_dates.add(date_key)
            if header:
                st.markdown("---")

    # All trip photos expander at bottom (collapsed — journal text is primary)
    if all_image_data:
        total = sum(1 for d in all_image_data if not d.get("video"))
        render_photo_browser(
            all_image_data, msg_idx,
            label=f"📷 All Trip Photos — {total} on record",
            expanded=False,
        )


@st.cache_data(ttl=300, show_spinner=False)
def _replay_trip_ids() -> frozenset:
    """Trips that have a 3D trip replay (built on the M3 by esc-mcp replay/build_all.py, kept on CORTEX)."""
    try:
        r = _api.get(f"{ESC_API_URL}/replay/trips", timeout=5)
        if r.status_code == 200:
            return frozenset(r.json().get("trips", []))
    except Exception:
        pass
    return frozenset()


def _render_map_link(trip_id: int):
    """Render map buttons: 2D Leaflet map (+ ▶ Play Trip when the trip has a 3D replay).
    The old 🏔️ 3D Terrain viewer was retired 2026-12-05; the replay shows the same terrain, better."""
    map_url   = f"{ESC_MAP_URL}/map/{trip_id}"
    replay_btn = ""
    if trip_id in _replay_trip_ids():
        replay_btn = (
            f'<a href="{ESC_MAP_URL}/map3d/{trip_id}/replay" target="_blank" rel="noopener" style="'
            'display:inline-block;padding:10px 22px;'
            'background:rgba(255,138,61,0.18);border:1px solid rgba(255,138,61,0.6);'
            'border-radius:8px;color:#ffc58f;text-decoration:none;font-weight:600;font-size:15px;'
            '">▶ Play Trip</a>'
        )
    st.markdown(
        f'<div style="display:flex;gap:10px;flex-wrap:wrap;margin-top:10px;">'
        f'<a href="{map_url}" target="_blank" rel="noopener" style="'
        'display:inline-block;padding:10px 22px;'
        'background:rgba(59,130,246,0.15);border:1px solid rgba(59,130,246,0.5);'
        'border-radius:8px;color:#93c5fd;text-decoration:none;font-weight:600;font-size:15px;'
        '">🗺️ Open Trip Map</a>'
        f'{replay_btn}'
        '</div>',
        unsafe_allow_html=True,
    )


@st.cache_data(ttl=15, show_spinner=False)
def fetch_stats():
    """Fetch database stats from ESC API."""
    try:
        r = _api.get(f"{ESC_API_URL}/stats", timeout=5)
        if r.status_code == 200:
            return r.json()
    except Exception:
        pass
    return None


@st.cache_data(ttl=15, show_spinner=False)
def check_health():
    """Check ESC API health."""
    try:
        r = _api.get(f"{ESC_API_URL}/health", timeout=5)
        if r.status_code == 200:
            data = r.json()
            return data.get("database") == "ok" and data.get("ollama", "").startswith("ok")
    except Exception:
        pass
    return False


@st.cache_data(ttl=15, show_spinner=False)
def fetch_model_status() -> dict:
    """Check if gemma4:26b is loaded and ready."""
    try:
        r = _api.get(f"{ESC_API_URL}/model_status", timeout=4)
        if r.status_code == 200:
            return r.json()
    except Exception:
        pass
    return {"status": "unknown", "label": "Unknown"}


def send_chat(message: str, history: list, mode: str = "photos") -> dict | None:
    """Send chat message to ESC API. The request_id lets Stop cancel just this question."""
    request_id = uuid.uuid4().hex
    st.session_state.current_request_id = request_id
    try:
        r = _api.post(
            f"{ESC_API_URL}/chat",
            json={"message": message, "history": history, "mode": mode, "request_id": request_id},
            timeout=REQUEST_TIMEOUT,
        )
        if r.status_code == 200:
            return r.json()
    except requests.exceptions.Timeout:
        return {"response": "The query timed out. Try a simpler question or be more specific about which tables to search.", "sql_trace": []}
    except Exception as e:
        return {"response": f"Connection error: {e}", "sql_trace": []}
    return None


REMEMBER_COOKIE = "esc_remember"
REMEMBER_DAYS = 30


def _set_remember_cookie(token: str | None, persistent: bool = True):
    """Write the sign-in cookie on the page (or delete it when token is None).
    Every login gets one - maps, photos and the family tree need it. "Keep me signed in"
    decides whether it lasts REMEMBER_DAYS or ends when the browser closes.
    Runs as a tiny script in a zero-height component; the cookie is scoped to /esc."""
    if token is None:
        lifetime = "; max-age=0"
    elif persistent:
        lifetime = f"; max-age={REMEMBER_DAYS * 86400}"
    else:
        lifetime = ""   # session cookie
    value = token or ""
    components.html(f"""<script>
        const secure = window.parent.location.protocol === "https:" ? "; Secure" : "";
        window.parent.document.cookie =
            "{REMEMBER_COOKIE}={value}; path=/esc{lifetime}; SameSite=Lax" + secure;
    </script>""", height=0)


def _signed_in(user: dict, persistent: bool):
    st.session_state.user = user
    st.session_state.session_id = user["session_id"]
    if user.get("remember_token"):
        st.session_state.remember_token = user["remember_token"]
        st.session_state.pending_cookie = (user["remember_token"], persistent)


def _try_resume():
    """After a refresh, log back in from the keep-me-signed-in cookie."""
    if st.session_state.get("user") or st.session_state.get("signed_out"):
        return
    token = st.context.cookies.get(REMEMBER_COOKIE)
    if not token:
        return
    try:
        r = _api.post(f"{ESC_API_URL}/auth/resume", json={"token": token}, timeout=10)
    except Exception:
        return  # API unreachable — fall through to the login page, keep the cookie
    if r.status_code == 200:
        st.session_state.user = r.json()
        st.session_state.session_id = st.session_state.user["session_id"]
        st.session_state.remember_token = token
    else:
        st.session_state.clear_cookie = True  # expired or revoked


def show_auth_page():
    """Login / Register page shown to unauthenticated users."""
    if st.session_state.pop("clear_cookie", False):
        _set_remember_cookie(None)

    # Keep the form a readable width instead of spanning the wide layout
    # (columns stack full-width on phones).
    _, mid, _ = st.columns([1, 1, 1])
    with mid:
        _auth_forms()


def _auth_forms():
    st.title("Family History Explorer")
    st.caption("Swayne Systems · Private access for Swayne family members")

    tab_login, tab_register = st.tabs(["Login", "Register"])

    with tab_login:
        username = st.text_input("Username", key="login_username")
        password = st.text_input("Password", type="password", key="login_password")
        remember = st.checkbox("Keep me signed in", value=True, key="login_remember")
        if st.button("Login", key="login_btn", use_container_width=True):
            if not username or not password:
                st.warning("Please enter your username and password.")
            else:
                try:
                    r = _api.post(
                        f"{ESC_API_URL}/auth/login",
                        json={"username": username, "password": password, "remember": True},
                        timeout=10,
                    )
                    if r.status_code == 200:
                        _signed_in(r.json(), persistent=remember)
                        st.rerun()
                    else:
                        st.error(r.json().get("detail", "Login failed."))
                except Exception as e:
                    st.error(f"Connection error: {e}")

    with tab_register:
        st.caption("Register using your RDX ID from the family database. Ask David if you don't know yours.")
        rdx_id = st.number_input("Your RDX ID", min_value=1, step=1, key="reg_rdx")
        first_name = st.text_input("Your first name or nickname (as it appears in the database)", key="reg_fname")
        new_username = st.text_input("Choose a username", key="reg_username")
        new_password = st.text_input("Choose a password (6+ characters)", type="password", key="reg_password")
        confirm_password = st.text_input("Confirm password", type="password", key="reg_confirm")
        reg_remember = st.checkbox("Keep me signed in", value=True, key="reg_remember")
        if st.button("Register", key="register_btn", use_container_width=True):
            if not all([rdx_id, first_name, new_username, new_password, confirm_password]):
                st.warning("Please fill in all fields.")
            elif new_password != confirm_password:
                st.error("Passwords do not match.")
            elif len(new_password) < 6:
                st.error("Password must be at least 6 characters.")
            else:
                try:
                    r = _api.post(
                        f"{ESC_API_URL}/auth/register",
                        json={
                            "rdx_id": int(rdx_id),
                            "first_name": first_name,
                            "username": new_username,
                            "password": new_password,
                            "remember": True,
                        },
                        timeout=10,
                    )
                    if r.status_code == 200:
                        _signed_in(r.json(), persistent=reg_remember)
                        st.rerun()
                    else:
                        st.error(r.json().get("detail", "Registration failed."))
                except Exception as e:
                    st.error(f"Connection error: {e}")


def main():
    # Auth gate — show login/register if not authenticated
    _try_resume()
    if not st.session_state.get("user"):
        show_auth_page()
        return
    if st.session_state.get("pending_cookie"):
        token, persistent = st.session_state.pop("pending_cookie")
        _set_remember_cookie(token, persistent)

    # === SIDEBAR ===
    st.sidebar.title("📷 Family History DB")
    st.sidebar.caption("Natural Language SQL Explorer")

    # Logged-in user + logout
    user = st.session_state.get("user", {})
    st.sidebar.markdown(f"**{user.get('display_name', 'User')}**")
    if st.sidebar.button("Logout", key="logout_btn"):
        try:
            _api.post(
                f"{ESC_API_URL}/auth/logout",
                params={"session_id": st.session_state.get("session_id"),
                        "token": st.session_state.get("remember_token")},
                timeout=5,
            )
        except Exception:
            pass
        for key in ["user", "session_id", "messages", "thinking", "active_mode", "pending_prompt",
                    "remember_token", "pending_cookie"]:
            st.session_state.pop(key, None)
        # This page's cookies were read when it loaded, so remember the logout for
        # the rest of this visit, and delete the cookie from the browser.
        st.session_state.signed_out = True
        st.session_state.clear_cookie = True
        st.rerun()

    # Change password
    with st.sidebar.expander("🔑 Change Password"):
        cp_current = st.text_input("Current password", type="password", key="cp_current")
        cp_new = st.text_input("New password (6+ chars)", type="password", key="cp_new")
        cp_confirm = st.text_input("Confirm new password", type="password", key="cp_confirm")
        if st.button("Update Password", key="cp_btn"):
            if not all([cp_current, cp_new, cp_confirm]):
                st.error("Please fill in all fields.")
            elif cp_new != cp_confirm:
                st.error("New passwords do not match.")
            elif len(cp_new) < 6:
                st.error("Password must be at least 6 characters.")
            else:
                try:
                    r = _api.post(
                        f"{ESC_API_URL}/auth/change_password",
                        json={"user_id": user["id"], "current_password": cp_current, "new_password": cp_new},
                        timeout=10,
                    )
                    if r.status_code == 200:
                        st.success("Password updated.")
                    else:
                        st.error(r.json().get("detail", "Failed to update password."))
                except Exception as e:
                    st.error(f"Connection error: {e}")

    # Activity log
    with st.sidebar.expander("📊 My Activity"):
        if st.button("Load Activity", key="activity_load_btn"):
            try:
                r = _api.get(f"{ESC_API_URL}/auth/activity", params={"user_id": user["id"]}, timeout=10)
                if r.status_code == 200:
                    st.session_state.activity_data = r.json()
            except Exception as e:
                st.error(f"Connection error: {e}")

        activity = st.session_state.get("activity_data")
        if activity:
            sessions = activity.get("sessions", [])
            queries = activity.get("queries", [])

            st.markdown("**Login History**")
            if sessions:
                for s in sessions[:10]:
                    login = s["login_at"][:16].replace("T", " ")
                    logout = s["logout_at"][:16].replace("T", " ") if s["logout_at"] else "active"
                    st.caption(f"In: {login} · Out: {logout}")
            else:
                st.caption("No sessions recorded.")

            st.markdown("**Query History**")
            if queries:
                for q in queries[:20]:
                    when = q["at"][:16].replace("T", " ")
                    st.caption(f"{when} — {q['query'][:60]}")
            else:
                st.caption("No queries recorded.")

            if queries and st.button("Clear Query History", key="clear_queries_btn"):
                try:
                    r = _api.delete(f"{ESC_API_URL}/auth/activity", params={"user_id": user["id"]}, timeout=10)
                    if r.status_code == 200:
                        st.session_state.activity_data["queries"] = []
                        st.success("Query history cleared.")
                        st.rerun()
                except Exception as e:
                    st.error(f"Connection error: {e}")

    # Mode selector
    st.sidebar.markdown("---")
    mode_choice = st.sidebar.radio(
        "Mode",
        options=["📷 Photos", "📖 Journals", "🗺️ Trip Map", "🌳 Family Tree"],
        index=0,
        help="Photos: search and display images\nJournals: read trip narrative entries\nTrip Map: view an interactive route map for any trip\nFamily Tree: pedigree ancestry chart"
    )
    if mode_choice == "📖 Journals":
        mode = "journals"
    elif mode_choice == "🗺️ Trip Map":
        mode = "map"
    elif mode_choice == "🌳 Family Tree":
        mode = "family_tree"
    else:
        mode = "photos"

    # Every trip with a replay, by year (page served by the ESC API, esc_replay_list.py)
    st.sidebar.link_button("▶ Trip Replays", f"{ESC_MAP_URL}/map3d/replays", width="stretch",
                           help="Every trip you can play as a 3D replay, listed by year")

    # Clear chat when mode changes
    if "active_mode" not in st.session_state:
        st.session_state.active_mode = mode
    if st.session_state.active_mode != mode:
        st.session_state.active_mode = mode
        st.session_state.messages = []
        st.session_state.thinking = False
        st.session_state.pop("pending_prompt", None)
        st.session_state.pop("ft_person_id", None)
        st.rerun()

    # Connection status
    st.sidebar.markdown("---")
    st.sidebar.subheader("Connection")
    healthy = check_health()
    if healthy:
        st.sidebar.success("Family database connected")
    else:
        st.sidebar.error("Family database unavailable")

    # Model status — use session flag while blocked so sidebar updates immediately
    if st.session_state.get("thinking", False):
        st.sidebar.info("gemma4:26b Thinking...")
    else:
        model_info = fetch_model_status()
        model_state = model_info.get("status", "unknown")
        if model_state == "ready":
            st.sidebar.success("gemma4:26b Ready")
        elif model_state == "idle":
            st.sidebar.warning("gemma4:26b Not Loaded")
            st.sidebar.caption("First query will take ~60s to load")
        else:
            st.sidebar.caption("gemma4 status unknown")


    # Database schema diagram
    schema_path = Path(__file__).parent / "ESC-Swayne-Database.png"
    if schema_path.exists():
        st.sidebar.markdown("---")
        st.sidebar.markdown("**Database Schema**")
        with open(schema_path, "rb") as f:
            schema_bytes = f.read()
        st.sidebar.image(schema_bytes, use_container_width=True)
        with st.sidebar.popover("🔍 Full size", use_container_width=True):
            st.image(schema_bytes, caption="ESC Swayne Database Schema", use_container_width=True)

    # Stop / Clear buttons
    st.sidebar.markdown("---")
    col1, col2 = st.sidebar.columns(2)
    if col1.button("⏹ Stop", help="Cancel your question that is still running"):
        request_id = st.session_state.get("current_request_id")
        if request_id:
            try:
                _api.post(f"{ESC_API_URL}/cancel", params={"request_id": request_id}, timeout=3)
            except Exception:
                pass
        st.sidebar.caption("Query stopped.")
    if col2.button("Clear Chat"):
        st.session_state.messages = []
        st.rerun()

    # Dashboard link
    st.sidebar.markdown("---")
    st.sidebar.markdown(
        '<a href="/" target="_self" style="display:block;text-align:center;'
        'background:rgba(99,102,241,0.2);border:1px solid rgba(99,102,241,0.4);'
        'border-radius:10px;padding:10px;color:#f1f5f9;text-decoration:none;'
        'font-weight:600;">Dashboard</a>',
        unsafe_allow_html=True,
    )

    # === FAMILY TREE MODE (no chat — standalone UI) ===
    if mode == "family_tree":
        start_id = (st.session_state.get("user") or {}).get("rdx_id") or 17
        full_url = f"{ESC_MAP_URL}/family/{start_id}"
        # CSS injected into the Streamlit page (not inside the component) so that
        # calc(100vh) refers to the real browser viewport, not the component iframe.
        # Streamlit's header is ~60px; the rest goes to the tree.
        st.markdown("""
<style>
[data-testid="stCustomComponentV1"] iframe {
    height: calc(100vh - 60px) !important;
    min-height: 400px;
}
</style>
""", unsafe_allow_html=True)
        components.html(f"""
<style>
  html, body {{ margin: 0; padding: 0; background: #0f1419; overflow: hidden; }}
  #top-bar {{ display: flex; align-items: center; padding: 6px 0 8px 0; }}
  #open-btn {{
    display: inline-block; padding: 6px 16px;
    background: rgba(59,130,246,0.15); border: 1px solid rgba(59,130,246,0.4);
    border-radius: 7px; color: #93c5fd; text-decoration: none;
    font-weight: 600; font-size: 13px; font-family: system-ui, sans-serif;
  }}
  #open-btn:hover {{ background: rgba(59,130,246,0.3); }}
  #tree-frame {{ display: block; width: 100%; border: none; border-radius: 8px; }}
</style>
<div id="top-bar">
  <a id="open-btn" href="{full_url}" target="_blank">🌳 Open Full Screen</a>
</div>
<iframe id="tree-frame" src="{full_url}" frameborder="0" scrolling="no"></iframe>
<script>
  function setHeight() {{
    const BAR_H = document.getElementById('top-bar').offsetHeight + 8;
    document.getElementById('tree-frame').style.height = (window.innerHeight - BAR_H) + 'px';
  }}
  setHeight();
  window.addEventListener('resize', setHeight);
</script>
""", height=900, scrolling=False)
        return  # Skip chat UI entirely

    # === MAIN CONTENT ===
    if mode == "journals":
        st.title("📖 Mike's Journal Magazine")
        st.caption("1,805 trip journals spanning the 1930s–2020s · Each journal opens as a photo magazine with day-by-day narrative and inline photos")
    elif mode == "map":
        st.title("🗺️ Trip Map")
        st.caption("Interactive route maps with GPS tracks, waypoints, and clickable photo locations")
    else:
        st.title("Family History Explorer")
        st.caption("144K photos · 3K people · 6.9K trips · 140+ years of Swayne family history")

    # Initialize session state
    if "messages" not in st.session_state:
        st.session_state.messages = []

    if mode == "map":
        welcome = """### Welcome to Trip Map

View interactive route maps for any trip in the database. Maps show GPS route segments (when available), ordered waypoints with elevation, and clickable 📷 camera icons that open photos from that location.

**How to use it:**

🗺️ **Name a specific trip:**
> "Show me the map for the 1959 Big Snow Mountain trip"
> "Map the 2011 Cascade Pass to Stehekin backpack"

🔍 **If multiple trips match**, I'll list them so you can pick the right one:
> "Show a map for a Nepal trip" → lists matching trips → "Map trip 5969"

🆔 **Use a trip ID directly:**
> "Map trip 640" · "Show map for trip 5859"

**Map features:**
- 🔴 GPS route line (CalTopo) when available, or dashed line connecting waypoints
- 🔵 DB waypoints with name and elevation
- 📷 Camera icons — click any to see a photo from that location"""
    elif mode == "journals":
        welcome = """### Welcome to Mike's Journal Magazine

Mike Swayne kept detailed trip journals from the 1930s through the 2020s — mountaineering, fishing, road trips, wildlife surveys, and family travels. When you open a specific journal, it renders as a **photo magazine**: day-by-day narrative with photos matched to each day inline, and a full trip photo gallery at the bottom.

**How to use it:**

📅 **Browse by topic or place** — returns a list of matching journals with excerpts:
> "Find fishing trip journals from the 1960s" · "Show me journals from Mount Rainier trips"

📖 **Open a specific journal** — renders the full photo magazine:
> "Tell me about the 1971 Alaska road trip" · "What happened on the 1996 Aconcagua climb?"

🔍 **Search by keyword** — searches both trip names and journal text:
> "Find any journal mentioning the Sockeye run" · "Find journals that mention bears"

**Name tip:** If you say "Michael" or "Elizabeth" I'll ask which one — Dad and brother share a name, as do Mom and sister."""
    else:
        welcome = """### Welcome to the Family History Explorer

Ask questions about the Swayne family database in plain English — I'll query 121 tables covering people, photos, trips, geographic features, species, and more.

**How results are returned:**

📊 **By default, results come back as a table** — all rows, no summarizing. If you'd like a written summary instead, just say *"summarize"* or *"give me an overview."*

📷 **Photos are only shown when you ask for them** — include *"show photos"* or *"show images"* in your question to get the image grid alongside the results.

🏔️ **"Climbing trips" vs "trips"** — saying *"climbing trips"* filters to officially tagged climbing expeditions (more accurate for elevation queries). *"Trips"* is broader and includes everything.

👤 **Names & nicknames** — first names and nicknames both work (*"Don"* or *"Donald"*, *"Mike"* or *"Michael"*).
- **Use a full name to go straight to the answer:** *"Don Ihlenfeldt"*, *"Mike Swayne"*, *"Michael Thomas"*.
- **A first name on its own often matches several people** — the database has many Dons, Mikes and Elizabeths. When that happens I'll list everyone who matches (most photographed first) — click the one you meant and I'll answer your original question. If I guess a name for you ("Assuming Eva means…"), click **Pick another** to switch.

📅 **Decades work naturally** — "trips in the 1970s," "photos from the 1990s," "species photographed in the 1960s" all work as expected."""

    # Question box near the top (inline, not pinned to the bottom). Submitting sets the pending prompt
    # and reruns so the sidebar shows "Thinking..." immediately.
    if mode == "map":
        input_placeholder = "Type a trip name here, then press Enter"
    elif mode == "journals":
        input_placeholder = "Type your question about a journal or trip here, then press Enter"
    else:
        input_placeholder = "Type your question here, then press Enter"
    def submit(prompt: str, display: str | None = None):
        """Queue a question. `display` is what the user's bubble shows when it differs
        from what is sent (a name button sends "2" but shows the person's name)."""
        msg = {"role": "user", "content": prompt}
        if display and display != prompt:
            msg["display"] = display
        st.session_state.messages.append(msg)
        st.session_state.thinking = True
        st.session_state.pending_prompt = prompt
        # Log the query (fire-and-forget, never block the UI)
        _user = st.session_state.get("user", {})
        if _user:
            try:
                _api.post(
                    f"{ESC_API_URL}/auth/log_query",
                    params={
                        "user_id": _user["id"],
                        "session_id": st.session_state.get("session_id"),
                        "query": display or prompt,
                    },
                    timeout=3,
                )
            except Exception:
                pass

    # A plain-words label: many users have never used a chat box before
    st.markdown(
        '<div class="esc-chat-label">💬 Chat</div>'
        '<div class="esc-chat-help">Type a question in the box below and press <b>Enter</b> '
        '(or click the <b>arrow</b> at the right). The answer appears underneath.</div>',
        unsafe_allow_html=True,
    )
    if prompt := st.container(key="esc_chat_box").chat_input(input_placeholder):
        submit(prompt)
        st.rerun()
    queued = st.session_state.pop("queued_question", None)
    if queued and not st.session_state.get("pending_prompt"):
        q_prompt, q_display, q_mode = queued
        submit(q_prompt, q_display)
        st.session_state.pending_mode = q_mode
        st.session_state.scroll_to_top = True
    if st.session_state.pop("scroll_to_top", False):
        # the answer appears at the top; the click was down in a photo gallery
        components.html("""<script>
const d = window.parent.document;
for (const sel of ['[data-testid="stMain"]', '[data-testid="stAppViewContainer"]', 'section.main']) {
  const el = d.querySelector(sel); if (el) el.scrollTo({top: 0, behavior: 'smooth'});
}
window.parent.scrollTo({top: 0, behavior: 'smooth'});
</script>""", height=0)

    def _choice_button(c: dict, key: str):
        # Name on the first line, counts/dates smaller and gray underneath
        label = f"{c['label']}  \n:gray[{c['detail']}]" if c.get("detail") else c["label"]
        st.button(label, key=key, width="stretch", on_click=submit,
                  args=(c["reply"], c.get("display") or (c["label"] if c["reply"].isdigit() or c["reply"] == "all" else None)),
                  disabled=bool(st.session_state.get("pending_prompt")))

    def render_which_choices(msg_idx: int, choices: list[dict]):
        """Buttons for "which Don did you mean?" - clicking one answers the question."""
        top = [c for c in choices if not c.get("more")]
        rest = [c for c in choices if c.get("more")]
        with st.container(key=f"chips_which_{msg_idx}"):
            for n, c in enumerate(top):
                _choice_button(c, f"which_{msg_idx}_{n}")
        if rest:
            with st.expander(f"{len(rest)} more people named {rest[0]['group']} (fewer photos)"):
                with st.container(key=f"chips_which_more_{msg_idx}"):
                    for n, c in enumerate(rest):
                        _choice_button(c, f"which_{msg_idx}_more_{n}")
        st.caption("Or type their full name in the question box.")

    def render_assumed_choices(msg_idx: int, choices: list[dict]):
        """Under an "Assuming Eva means …" note: ask the same question about someone else."""
        groups = {}
        for c in choices:
            groups.setdefault((c["group"], c.get("assumed", "")), []).append(c)
        for g, ((name, assumed), cs) in enumerate(groups.items()):
            with st.expander(f"Not {assumed}? Pick another {name}"):
                with st.container(key=f"chips_alt_{msg_idx}_{g}"):
                    for n, c in enumerate(cs):
                        _choice_button(c, f"alt_{msg_idx}_{g}_{n}")

    def render_trip_choices(msg_idx: int, choices: list[dict]):
        """One button per trip in the answer - opens its photos / map / journal directly."""
        if not choices:
            return
        action = {"📷": "see its photos", "🗺️": "open its map", "📖": "read its journal"}
        icons = {c["label"].split(" ", 1)[0] for c in choices}
        verbs = [action[i] for i in action if i in icons]
        st.caption("Click a trip to " + " or ".join(verbs) + ":")
        top = [c for c in choices if not c.get("more")]
        rest = [c for c in choices if c.get("more")]
        with st.container(key=f"chips_trip_{msg_idx}"):
            for n, c in enumerate(top):
                _choice_button(c, f"trip_{msg_idx}_{n}")
        if rest:
            with st.expander(f"{len(rest)} more trips"):
                with st.container(key=f"chips_trip_more_{msg_idx}"):
                    for n, c in enumerate(rest):
                        _choice_button(c, f"trip_{msg_idx}_more_{n}")

    def render_answer_text(msg_idx: int, message: dict, is_latest: bool):
        """The answer's text, with name buttons where they belong."""
        choices = message.get("choices") or []
        kind = message.get("choice_kind")
        if kind == "which" and choices:
            if is_latest:   # a pick only makes sense as the answer to the latest question
                st.markdown(message.get("display_text") or message["content"])
                render_which_choices(msg_idx, choices)
            else:
                st.markdown(message["content"])
            return
        content = message["content"]
        if kind == "assumed" and choices:
            paras = content.split("\n\n")
            k = 0
            while k < len(paras) and paras[k].startswith("*Assuming "):
                k += 1
            if k:
                st.markdown("\n\n".join(paras[:k]))
                render_assumed_choices(msg_idx, choices)
                content = "\n\n".join(paras[k:])
            else:
                render_assumed_choices(msg_idx, choices)
        if content.strip():
            st.markdown(content)

    # The long instructions live in a collapsed section so they don't push the answers down.
    with st.expander("💡 How to ask", expanded=False):
        st.markdown(welcome.split("\n", 1)[1].lstrip() if welcome.startswith("###") else welcome)

    def who_label(message: dict | None, role: str = "assistant"):
        """Plain-words speaker label on every bubble ("You asked:" / "Answer:")."""
        if role == "user":
            text = "You asked:"
        elif message and (message.get("choice_kind") == "which"
                          or message.get("content", "").startswith("Who do you mean by")):
            text = "Question for you:"
        else:
            text = "Answer:"
        st.markdown(f'<div class="esc-who">{text}</div>', unsafe_allow_html=True)

    def render_message(msg_idx, message):
        is_latest = msg_idx == len(st.session_state.messages) - 1
        with st.chat_message(message["role"]):
            who_label(message, message["role"])
            if message["role"] == "user":
                st.markdown(message.get("display") or message["content"])
            elif message.get("is_magazine"):
                if message.get("choice_kind") == "assumed" and message.get("choices"):
                    render_assumed_choices(msg_idx, message["choices"])
                render_journal_magazine(
                    message["content"],
                    message.get("day_photos", []),
                    message.get("image_data", []),
                    msg_idx,
                )
            else:
                render_answer_text(msg_idx, message, is_latest)
                render_trip_choices(msg_idx, message.get("trip_choices") or [])
                if message.get("image_data"):
                    render_photo_browser(message["image_data"], msg_idx)
                if message.get("map_trip_id"):
                    _render_map_link(message["map_trip_id"])
                if (mode == "journals" and not message.get("is_magazine") and not message.get("trip_choices")
                        and "(TripID:" in message.get("content", "")):
                    st.info("💡 To open a journal as a photo magazine, ask about a specific trip — e.g. *\"Tell me about the [trip name]\"*")

            # Show SQL trace if present
            if message.get("sql_trace"):
                with st.expander("SQL Queries", expanded=False):
                    for i, trace in enumerate(message["sql_trace"]):
                        st.code(trace.get("sql", ""), language="sql")
                        if trace.get("result_preview"):
                            st.markdown(trace["result_preview"][:300])

    # Group the conversation into exchanges (a question + its answer) and show the newest first.
    exchanges = []
    for i, m in enumerate(st.session_state.messages):
        if m["role"] == "user" or not exchanges:
            exchanges.append([])
        exchanges[-1].append(i)
    waiting = exchanges.pop() if st.session_state.get("pending_prompt") and exchanges else []
    for i in waiting:  # the question being answered right now goes on top
        render_message(i, st.session_state.messages[i])

    # Answer the pending question right under it, above the older exchanges.
    if mode == "journals":
        spinner_text = "Retrieving journal..."
    elif mode == "map":
        spinner_text = "Searching trips..."
    else:
        spinner_text = "Querying the database..."
    if st.session_state.get("pending_prompt"):
        prompt = st.session_state.pop("pending_prompt")
        req_mode = st.session_state.pop("pending_mode", mode)   # a 🔍-panel button may ask in another mode
        with st.chat_message("assistant"):
            label_slot = st.empty()   # filled once we know if it's an answer or a question back
            with st.spinner(spinner_text):
                history = [
                    {"role": m["role"], "content": m["content"]}
                    for m in st.session_state.messages[:-1]
                    if m["role"] in ("user", "assistant")
                ]
                result = send_chat(prompt, history, mode=req_mode)

                if result:
                    image_data = result.get("image_data", [])
                    day_photos = result.get("day_photos", []) if req_mode == "journals" else []
                    new_msg_idx = len(st.session_state.messages)
                    is_magazine = req_mode == "journals" and bool(image_data or day_photos)

                    map_trip_id = result.get("map_trip_id")
                    new_msg = {
                        "role": "assistant",
                        "content": result["response"],
                        "choices": result.get("choices", []),
                        "choice_kind": result.get("choice_kind", ""),
                        "display_text": result.get("display_text", ""),
                        "trip_choices": result.get("trip_choices", []),
                    }

                    with label_slot.container():
                        who_label(new_msg)
                    if is_magazine:
                        if new_msg["choice_kind"] == "assumed" and new_msg["choices"]:
                            render_assumed_choices(new_msg_idx, new_msg["choices"])
                        render_journal_magazine(
                            result["response"], day_photos, image_data, new_msg_idx
                        )
                    else:
                        render_answer_text(new_msg_idx, new_msg, True)
                        render_trip_choices(new_msg_idx, new_msg["trip_choices"])
                        if image_data:
                            render_photo_browser(image_data, new_msg_idx)
                        if map_trip_id:
                            _render_map_link(map_trip_id)
                        # In journals mode, if the response is a search list (not a full journal),
                        # prompt the user to ask about a specific trip to open the photo magazine
                        if (mode == "journals" and not is_magazine and not new_msg["trip_choices"]
                                and "(TripID:" in result.get("response", "")):
                            st.info("💡 To open a journal as a photo magazine, ask about a specific trip — e.g. *\"Tell me about the [trip name]\"*")

                    sql_trace = result.get("sql_trace", [])
                    trace_label = "Journal Queries" if mode == "journals" else "SQL Queries"
                    if sql_trace:
                        with st.expander(trace_label, expanded=False):
                            for trace in sql_trace:
                                sql_text = trace.get("sql", "")
                                if sql_text.startswith("get_journal("):
                                    st.code(sql_text, language="text")
                                else:
                                    st.code(sql_text, language="sql")
                                if trace.get("result_preview"):
                                    st.markdown(trace["result_preview"][:300])

                    timing = result.get("timing_ms", 0)
                    if timing:
                        st.caption(f"Completed in {timing / 1000:.1f}s using {result.get('model', 'unknown')}")

                    st.session_state.messages.append({
                        **new_msg,
                        "sql_trace": sql_trace,
                        "image_data": image_data,
                        "day_photos": day_photos,
                        "is_magazine": is_magazine,
                        "map_trip_id": map_trip_id,
                    })
                else:
                    error_msg = "The family database is temporarily unavailable — please try again in a minute."
                    st.error(error_msg)
                    st.session_state.messages.append({"role": "assistant", "content": error_msg})

        st.session_state.thinking = False

    for exchange in reversed(exchanges):
        for i in exchange:
            render_message(i, st.session_state.messages[i])


if __name__ == "__main__":
    main()
