"""
Spotify → YouTube Music matching without changing ytmservices.py.

Uses the same idea as YTM→Spotify: search by title + artist, then treat a result
as a match when |Δ duration| <= tolerance (default 5s).

YTMusic is used directly here for search and playlist writes; YTMService stays
only for reading YTM playlists.
"""

from __future__ import annotations

import os
import time
from typing import Any

from ytmusicapi import YTMusic

from .spotify_service import SpotifyService

DEFAULT_DURATION_TOLERANCE_SEC = 5
DEFAULT_SEARCH_LIMIT = 15
DEFAULT_YTM_OAUTH_PATH = "oauth.json"


def _spotify_duration_sec(track: dict[str, Any]) -> float | None:
    ms = track.get("duration_ms")
    if ms is None:
        return None
    return float(ms) / 1000.0


def _ytm_candidate_seconds(hit: dict[str, Any]) -> int | None:
    if hit.get("resultType") != "song":
        return None
    sec = hit.get("duration_seconds")
    if sec is not None:
        return int(sec)
    return None


class SpotifyToYTMMatcher:
    def __init__(
        self,
        *,
        ytm_oauth_path: str | None = None,
        spotify: SpotifyService | None = None,
        duration_tolerance_sec: float = DEFAULT_DURATION_TOLERANCE_SEC,
        search_limit: int = DEFAULT_SEARCH_LIMIT,
        search_delay_sec: float = 0.0,
    ):
        path = ytm_oauth_path or os.getenv("YTM_OAUTH_JSON", DEFAULT_YTM_OAUTH_PATH)
        self.ytm = YTMusic(path)
        self.spotify = spotify or SpotifyService()
        self.tolerance = duration_tolerance_sec
        self.search_limit = search_limit
        self.search_delay_sec = search_delay_sec

    def build_search_query(self, track: dict[str, Any]) -> str:
        title = (track.get("title") or "").strip()
        artist = (track.get("artist") or "").strip()
        return f"{title} {artist}".strip()

    def find_ytm_song(self, spotify_track: dict[str, Any]) -> dict[str, Any] | None:
        """
        Returns the first YTM search hit whose duration is within tolerance of Spotify's,
        or None if no candidate qualifies.
        """
        if spotify_track.get("type") not in (None, "track"):
            return None

        spot_sec = _spotify_duration_sec(spotify_track)
        if spot_sec is None:
            return None

        q = self.build_search_query(spotify_track)
        if not q:
            return None

        results = self.ytm.search(q, filter="songs", limit=self.search_limit)
        if self.search_delay_sec:
            time.sleep(self.search_delay_sec)

        best: tuple[float, dict[str, Any]] | None = None
        for hit in results:
            ytm_sec = _ytm_candidate_seconds(hit)
            if ytm_sec is None:
                continue
            delta = abs(float(ytm_sec) - spot_sec)
            if delta <= self.tolerance:
                if best is None or delta < best[0]:
                    best = (delta, hit)

        return best[1] if best else None

    def match_playlist_tracks(
        self, spotify_playlist_id_or_url: str
    ) -> dict[str, Any]:
        """
        Fetches Spotify playlist tracks and attempts YTM matches.

        Returns a structure suitable for logging or API responses, including
        unmatched rows for manual follow-up.
        """
        data = self.spotify.get_playlist_data(spotify_playlist_id_or_url)
        if data.get("error"):
            return data

        matches: list[dict[str, Any]] = []
        unmatched: list[dict[str, Any]] = []

        for track in data.get("tracks") or []:
            ytm = self.find_ytm_song(track)
            row = {
                "spotify": {
                    "title": track.get("title"),
                    "artist": track.get("artist"),
                    "duration_ms": track.get("duration_ms"),
                    "spotify_id": track.get("spotify_id"),
                },
            }
            if ytm and ytm.get("videoId"):
                row["ytm"] = {
                    "videoId": ytm.get("videoId"),
                    "title": ytm.get("title"),
                    "duration_seconds": ytm.get("duration_seconds"),
                }
                matches.append(row)
            else:
                unmatched.append(row)

        return {
            "playlist_title": data.get("playlist_title"),
            "matched": len(matches),
            "unmatched": len(unmatched),
            "matches": matches,
            "unmatched_tracks": unmatched,
        }

    def create_ytm_playlist_from_spotify(
        self,
        spotify_playlist_id_or_url: str,
        *,
        ytm_title: str | None = None,
        description: str = "",
        privacy_status: str = "PRIVATE",
        add_duplicates: bool = False,
    ) -> dict[str, Any]:
        """
        Match tracks, create a new YTM playlist, append matched videoIds in order.
        Unmatched Spotify rows are omitted (listed in the response).
        """
        report = self.match_playlist_tracks(spotify_playlist_id_or_url)
        if report.get("error"):
            return report

        title = ytm_title or report.get("playlist_title") or "Spotify import"
        playlist_id = self.ytm.create_playlist(title, description, privacy_status)
        if not isinstance(playlist_id, str):
            return {"error": "Failed to create YTM playlist", "details": playlist_id}

        video_ids = [
            m["ytm"]["videoId"]
            for m in report["matches"]
            if m.get("ytm", {}).get("videoId")
        ]

        add_result = None
        if video_ids:
            add_result = self.ytm.add_playlist_items(
                playlist_id, video_ids=video_ids, duplicates=add_duplicates
            )

        return {
            "ytm_playlist_id": playlist_id,
            "ytm_playlist_title": title,
            "added_count": len(video_ids),
            "add_result": add_result,
            "unmatched_tracks": report["unmatched_tracks"],
        }
