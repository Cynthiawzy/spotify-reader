import os
import spotipy
from spotipy.exceptions import SpotifyException
from spotipy.oauth2 import SpotifyOAuth


def _normalize_playlist_id(playlist_id_or_url):
    """
    Cleans user input to extract a raw Spotify playlist ID.
    """
    clean = (playlist_id_or_url or "").strip()
    if "open.spotify.com" in clean and "/playlist/" in clean:
        clean = clean.split("/playlist/")[1].split("?")[0]
    elif "playlist/" in clean:
        clean = clean.split("playlist/")[1].split("?")[0]
    elif clean.startswith("spotify:playlist:"):
        clean = clean.split(":")[-1]
    return clean


def _extract_playable(item):
    """
    Filters out local files and ensures the item is a valid track or episode.
    """
    playable = item.get("track") or item.get("item")
    if not playable or playable.get("is_local"):
        return None
    return playable


def _format_track(playable):
    """
    Standardizes Spotify metadata into a flat dictionary for the AI matching agent.
    """
    if playable.get("type") == "episode":
        title = playable.get("name") or "Unknown Episode"
        artist = ((playable.get("show") or {}).get("name")) or "Unknown Podcast"
        album = None
        duration_ms = playable.get("duration_ms")
    else:
        title = playable.get("name") or "Unknown Title"
        artists = [a.get("name") for a in (playable.get("artists") or []) if a.get("name")]
        artist = ", ".join(artists) if artists else "Unknown Artist"
        album = ((playable.get("album") or {}).get("name")) or None
        duration_ms = playable.get("duration_ms")

    return {
        "title": title,
        "artist": artist,
        "album": album,
        "duration_ms": duration_ms,
        "spotify_id": playable.get("id"),
        "spotify_uri": playable.get("uri"),
        "type": playable.get("type"),
    }


def _build_spotify_client():
    """
    Initializes the Spotify API client using environment credentials.
    """
    client_id = os.getenv("SPOTIPY_CLIENT_ID")
    client_secret = os.getenv("SPOTIPY_CLIENT_SECRET")
    redirect_uri = os.getenv("SPOTIPY_REDIRECT_URI")
    
    if not all([client_id, client_secret, redirect_uri]):
        raise RuntimeError(
            "Missing Spotify env vars. Set SPOTIPY_CLIENT_ID, SPOTIPY_CLIENT_SECRET, SPOTIPY_REDIRECT_URI."
        )

    scope = os.getenv("SPOTIPY_SCOPE") or "playlist-read-private playlist-read-collaborative"
    auth_manager = SpotifyOAuth(
        client_id=client_id,
        client_secret=client_secret,
        redirect_uri=redirect_uri,
        scope=scope,
        cache_path=os.getenv("SPOTIPY_CACHE_PATH") or ".spotify_token_cache",
        open_browser=False,
    )
    return spotipy.Spotify(auth_manager=auth_manager)


def _spotify_error_details(exc):
    """
    Parses SpotifyException objects into readable status codes and messages.
    """
    status = getattr(exc, "http_status", None)
    message = str(exc)
    if isinstance(getattr(exc, "msg", None), str) and exc.msg:
        message = exc.msg
    return status, message


class SpotifyService:
    def __init__(self, client=None):
        """
        Connects to Spotify; allows injection of a custom client for testing.
        """
        self.sp = client or _build_spotify_client()

    def get_playlist_data(self, playlist_id_or_url):
        """
        Fetches full playlist content and metadata. 
        Returns a dictionary formatted for cross-platform matching.
        """
        playlist_id = _normalize_playlist_id(playlist_id_or_url)
        if not playlist_id:
            return {"error": "No playlist ID provided"}

        try:
            meta = self.sp.playlist(playlist_id, fields="id,name,public,owner(display_name,id)")
            title = meta.get("name")
            public_flag = meta.get("public")
            owner = meta.get("owner") or {}
        except SpotifyException as e:
            status, message = _spotify_error_details(e)
            return {"error": message, "status": status}

        tracks = []
        try:
            results = self.sp.playlist_items(playlist_id, market="from_token")
            while results:
                for item in results.get("items") or []:
                    playable = _extract_playable(item or {})
                    if playable:
                        tracks.append(_format_track(playable))
                results = self.sp.next(results) if results.get("next") else None
        except SpotifyException as e:
            status, message = _spotify_error_details(e)
            if status == 403:
                message = (
                    f"{message} (Forbidden). This usually means the playlist isn't API-public "
                    "(it may be private/unlisted) or the authorized Spotify user doesn't have access."
                )
            return {"error": message, "status": status, "playlist_title": title}

        return {
            "playlist_title": title,
            "playlist_public": public_flag,
            "owner": {"id": owner.get("id"), "display_name": owner.get("display_name")},
            "track_count": len(tracks),
            "tracks": tracks,
        }