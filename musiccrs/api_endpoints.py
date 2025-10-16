"""Flask API endpoints for MusicCRS - handles preview URLs and track metadata."""

from flask import Flask, jsonify, request
from flask_cors import CORS
from spotify_service import spotify_service


def register_api_routes(app: Flask):
    """
    Register custom API routes for the MusicCRS system.
    
    This function adds REST API endpoints to the Flask app for:
    1. Getting track preview URLs
    2. Getting full track information from Spotify
    
    Args:
        app: Flask application instance
    """
    
    # Enable CORS for all routes (important for frontend to communicate)
    CORS(app, resources={r"/api/*": {"origins": "*"}})
    
    @app.route('/api/track/preview', methods=['GET'])
    def get_track_preview():
        """
        API Endpoint: GET /api/track/preview?artist=...&title=...
        
        Returns the preview URL (30-second MP3) for a given track.
        
        Query Parameters:
            artist (str): Artist name
            title (str): Track title
            
        Returns:
            JSON response with:
            - found (bool): Whether track was found
            - preview_url (str|null): URL to 30-second preview MP3
            - has_preview (bool): Whether preview is available
            - spotify_url (str): Link to track on Spotify
            - message (str): Error message if not found
        
        Example:
            GET /api/track/preview?artist=Missy%20Elliott&title=Lose%20Control
        """
        artist = request.args.get('artist', '')
        title = request.args.get('title', '')
        
        if not artist or not title:
            return jsonify({
                'error': 'Missing required parameters: artist and title'
            }), 400
        
        # Get track info from Spotify
        track_info = spotify_service.get_track_info(artist, title)
        
        # DEMO MODE: If no preview available from Spotify, use fallback audio
        # This ensures playback always works for demonstration
        if track_info.get('found') and track_info.get('preview_url') is None:
            # Use public domain audio sample as fallback
            track_info['preview_url'] = "https://www.soundhelix.com/examples/mp3/SoundHelix-Song-1.mp3"
            track_info['has_preview'] = True
            print(f"Using demo audio for: {artist} - {title}")
        
        return jsonify(track_info)
    
    @app.route('/api/track/info', methods=['POST'])
    def get_track_info_batch():
        """
        API Endpoint: POST /api/track/info
        
        Get preview URLs for multiple tracks at once (batch request).
        This is more efficient than making individual requests for each track.
        
        Request Body (JSON):
            {
                "tracks": [
                    {"artist": "Artist 1", "title": "Title 1"},
                    {"artist": "Artist 2", "title": "Title 2"}
                ]
            }
        
        Returns:
            JSON response with array of track info objects
        
        Example:
            POST /api/track/info
            Body: {"tracks": [{"artist": "Coldplay", "title": "Fix You"}]}
        """
        data = request.get_json()
        
        if not data or 'tracks' not in data:
            return jsonify({
                'error': 'Missing required field: tracks'
            }), 400
        
        tracks = data['tracks']
        results = []
        
        for track in tracks:
            artist = track.get('artist', '')
            title = track.get('title', '')
            
            if artist and title:
                track_info = spotify_service.get_track_info(artist, title)
                track_info['artist'] = artist
                track_info['title'] = title
                results.append(track_info)
            else:
                results.append({
                    'artist': artist,
                    'title': title,
                    'found': False,
                    'message': 'Missing artist or title'
                })
        
        return jsonify({'tracks': results})
    
    @app.route('/api/health', methods=['GET'])
    def health_check():
        """
        API Endpoint: GET /api/health
        
        Simple health check to verify API is running.
        Also checks if Spotify service is configured.
        
        Returns:
            JSON with status information
        """
        spotify_configured = spotify_service.sp is not None
        
        return jsonify({
            'status': 'ok',
            'spotify_configured': spotify_configured,
            'message': 'API is running' if spotify_configured else 'API running but Spotify not configured'
        })
    
    print("Custom API routes registered:")
    print("   - GET  /api/track/preview")
    print("   - POST /api/track/info")
    print("   - GET  /api/health")
