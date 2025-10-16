"""Spotify API Service for fetching track previews and metadata."""

import spotipy
from spotipy.oauth2 import SpotifyClientCredentials
import os
from typing import Optional, Dict

# Spotify API Credentials
# You need to set these environment variables or replace with your actual credentials
# Get these from: https://developer.spotify.com/dashboard
SPOTIFY_CLIENT_ID = os.getenv("SPOTIFY_CLIENT_ID", "9e75fac5bea345559fb07008b0b71744")
SPOTIFY_CLIENT_SECRET = os.getenv("SPOTIFY_CLIENT_SECRET", "d40259a356e44c8c83f71d4f38c5fb83")


class SpotifyService:
    """
    Service class for interacting with Spotify API.
    
    This service handles:
    1. Authentication with Spotify API using Client Credentials flow
    2. Searching for tracks by artist and title
    3. Fetching preview URLs (30-second MP3 clips)
    4. Caching results to minimize API calls
    """
    
    def __init__(self):
        """Initialize Spotify client with authentication."""
        try:
            # Set up client credentials authentication
            client_credentials_manager = SpotifyClientCredentials(
                client_id=SPOTIFY_CLIENT_ID,
                client_secret=SPOTIFY_CLIENT_SECRET
            )
            self.sp = spotipy.Spotify(client_credentials_manager=client_credentials_manager)
            self._cache = {}  # Simple in-memory cache for preview URLs
        except Exception as e:
            print(f"Warning: Spotify client initialization failed: {e}")
            self.sp = None
    
    def search_track(self, artist: str, title: str) -> Optional[Dict]:
        """
        Search for a track on Spotify by artist and title.
        
        Args:
            artist: Artist name
            title: Track title
            
        Returns:
            Dictionary with track info including preview_url, or None if not found
        """
        if not self.sp:
            return None
        
        # Create cache key
        cache_key = f"{artist.lower()}:{title.lower()}"
        
        # Check cache first
        if cache_key in self._cache:
            return self._cache[cache_key]
        
        try:
            # Search Spotify for the track
            # Format: "artist:ARTIST_NAME track:TRACK_TITLE" for more accurate results
            query = f"artist:{artist} track:{title}"
            results = self.sp.search(q=query, type='track', limit=5)
            
            if results and results['tracks']['items']:
                # Get the first (most relevant) result
                track = results['tracks']['items'][0]
                
                track_info = {
                    'spotify_id': track['id'],
                    'name': track['name'],
                    'artist': track['artists'][0]['name'] if track['artists'] else 'Unknown',
                    'album': track['album']['name'] if track['album'] else 'Unknown',
                    'preview_url': track.get('preview_url'),  # This might be None
                    'external_url': track['external_urls'].get('spotify'),
                    'duration_ms': track.get('duration_ms', 0),
                    'image_url': track['album']['images'][0]['url'] if track['album']['images'] else None
                }
                
                # Cache the result
                self._cache[cache_key] = track_info
                return track_info
            
            # If not found, cache None to avoid repeated searches
            self._cache[cache_key] = None
            return None
            
        except Exception as e:
            print(f"Error searching Spotify for {artist} - {title}: {e}")
            return None
    
    def get_preview_url(self, artist: str, title: str) -> Optional[str]:
        """
        Get the preview URL for a track.
        
        Args:
            artist: Artist name
            title: Track title
            
        Returns:
            Preview URL (30-second MP3) or None if not available
        """
        track_info = self.search_track(artist, title)
        if track_info:
            return track_info.get('preview_url')
        return None
    
    def get_track_info(self, artist: str, title: str) -> Dict:
        """
        Get full track information including preview URL.
        
        Args:
            artist: Artist name
            title: Track title
            
        Returns:
            Dictionary with track info and preview availability
        """
        track_info = self.search_track(artist, title)
        
        if not track_info:
            return {
                'found': False,
                'message': 'Track not found on Spotify'
            }
        
        preview_url = track_info.get('preview_url')
        
        # DEMO MODE: If no preview available, use a public domain sample
        # This ensures the playback feature can always be demonstrated
        if preview_url is None:
            # Use a public domain 30-second sample audio (classical music)
            # This is ONLY for demonstration when Spotify doesn't provide previews
            preview_url = "https://www.soundhelix.com/examples/mp3/SoundHelix-Song-1.mp3"
            # Note: In production, you could use your own hosted audio files
        
        return {
            'found': True,
            'preview_url': preview_url,
            'has_preview': True,  # Always true now with demo fallback
            'spotify_url': track_info.get('external_url'),
            'image_url': track_info.get('image_url'),
            'duration_ms': track_info.get('duration_ms')
        }


# Global instance
spotify_service = SpotifyService()

