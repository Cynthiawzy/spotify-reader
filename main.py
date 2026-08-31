import os
from dotenv import load_dotenv
import spotipy
from spotipy.oauth2 import SpotifyClientCredentials

# Load environment variables from .env
load_dotenv()

def fetch_playlist_metadata(playlist_url):
    """
    the_bar: Authenticates with Spotify and extracts song/artist info.
    variables: 
        - playlist_url (str): The full share URL or ID of the Spotify playlist.
    functionality: Uses the Web API to loop through tracks and print them.
    """
    
    # Auth setup using credentials from .env
    auth_manager = SpotifyClientCredentials(
        client_id=os.getenv('SPOTIPY_CLIENT_ID'),
        client_secret=os.getenv('SPOTIPY_CLIENT_SECRET')
    )
    sp = spotipy.Spotify(auth_manager=auth_manager)

    # Extract ID from URL if necessary
    if "open.spotify.com" in playlist_url:
        playlist_id = playlist_url.split("/")[-1].split("?")[0]
    else:
        playlist_id = playlist_url

    results = sp.playlist_items(playlist_id)
    tracks = results['items']

    # Handle large playlists (pagination)
    while results['next']:
        results = sp.next(results)
        tracks.extend(results['items'])

    print(f"{'SONG NAME':<35} | {'ARTIST':<25}")
    print("-" * 65)

    for item in tracks:
        track = item['track']
        if track:
            name = track['name']
            # Using underscore naming for internal variables
            artist_list = [artist['name'] for artist in track['artists']]
            primary_artists = ", ".join(artist_list)
            
            print(f"{name[:33]:<35} | {primary_artists[:25]}")

if __name__ == "__main__":
    # Replace with any public playlist link to test
    target_url = "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM3M"
    fetch_playlist_metadata(target_url)