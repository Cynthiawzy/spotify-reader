import os
from typing import List, Dict, Optional
from dotenv import load_dotenv
import spotipy
from spotipy.oauth2 import SpotifyOAuth
from spotipy.exceptions import SpotifyException

load_dotenv()

CLIENT_ID = os.getenv("SPOTIPY_CLIENT_ID")
CLIENT_SECRET = os.getenv("SPOTIPY_CLIENT_SECRET")
REDIRECT_URI = os.getenv("SPOTIPY_REDIRECT_URI")

# --- Helpers ---

def _normalize_playlist_id(playlist_id_or_url: str) -> str:
    clean_id = (playlist_id_or_url or "").strip()
    if "playlist/" in clean_id:
        clean_id = clean_id.split("playlist/")[1].split("?")[0]
    elif clean_id.startswith("spotify:playlist:"):
        clean_id = clean_id.split(":")[-1]
    return clean_id

def _extract_track_info(item: Dict) -> Optional[Dict]:
    playable = item.get("track") or item.get("item")
    if not playable:
        return None

    if playable.get("type") == "episode":
        title = playable.get("name", "Unknown Episode")
        artist = (playable.get("show") or {}).get("name", "Unknown Podcast")
    else:
        title = playable.get("name", "Unknown Title")
        artists = [a.get("name") for a in playable.get("artists", []) if a.get("name")]
        artist = ", ".join(artists) if artists else "Unknown Artist"

    return {
        "title": title,
        "artist": artist,
        "spotify_id": playable.get("id")
    }

# --- Core API Logic ---

def get_spotify_client() -> Optional[spotipy.Spotify]:
    if not all([CLIENT_ID, CLIENT_SECRET, REDIRECT_URI]):
        return None

    try:
        scope = "playlist-read-private playlist-read-collaborative"
        auth_manager = SpotifyOAuth(
            client_id=CLIENT_ID,
            client_secret=CLIENT_SECRET,
            redirect_uri=REDIRECT_URI,
            scope=scope,
            cache_path=".spotify_token_cache"
        )
        return spotipy.Spotify(auth_manager=auth_manager)
    except Exception:
        return None

def fetch_spotify_playlist_songs(sp: spotipy.Spotify, playlist_input: str) -> List[Dict]:
    target_id = _normalize_playlist_id(playlist_input)
    song_list = []

    try:
        results = sp.playlist_items(target_id)
        
        while results:
            for item in results['items']:
                track_data = _extract_track_info(item)
                if track_data:
                    song_list.append(track_data)
            results = sp.next(results) if results['next'] else None
    except SpotifyException as e:
        print(f"API Error: {e.http_status} for ID {target_id}")
    
    return song_list

# --- Execution ---

def run_diagnostic_test():
    sp = get_spotify_client()
    if not sp:
        return

    test_id = os.getenv("SPOTIPY_TEST_PLAYLIST_ID")
    if not test_id:
        user_playlists = sp.current_user_playlists(limit=1)
        if user_playlists['items']:
            test_id = user_playlists['items'][0]['id']

    if test_id:
        songs = fetch_spotify_playlist_songs(sp, test_id)
        for song in songs:
            print(f" - {song['title']} | {song['artist']}")

if __name__ == "__main__":
    run_diagnostic_test()