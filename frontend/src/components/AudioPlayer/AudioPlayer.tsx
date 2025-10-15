import React, { useState, useRef, useEffect } from "react";
import "./AudioPlayer.css";

interface AudioPlayerProps {
  previewUrl: string | null;
  trackName: string;
  artistName: string;
  onClose?: () => void;
}

/**
 * AudioPlayer Component - R3.6 Implementation
 * 
 * A compact audio player for playing 30-second Spotify preview tracks.
 * 
 * Features:
 * - Play/Pause control
 * - Progress bar with seek functionality
 * - Current time / Duration display
 * - Volume control
 * - Visual feedback for loading and errors
 * 
 * Props:
 * - previewUrl: URL to the 30-second MP3 preview (or null if not available)
 * - trackName: Name of the track being played
 * - artistName: Name of the artist
 * - onClose: Optional callback when player is closed
 */
export default function AudioPlayer({ 
  previewUrl, 
  trackName, 
  artistName, 
  onClose 
}: AudioPlayerProps) {
  const audioRef = useRef<HTMLAudioElement>(null);
  const [isPlaying, setIsPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [volume, setVolume] = useState(1);
  const [isLoading, setIsLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  // Format time in MM:SS format
  const formatTime = (seconds: number): string => {
    if (isNaN(seconds)) return "0:00";
    const mins = Math.floor(seconds / 60);
    const secs = Math.floor(seconds % 60);
    return `${mins}:${secs.toString().padStart(2, "0")}`;
  };

  // Handle play/pause toggle
  const togglePlayPause = async () => {
    if (!audioRef.current || !previewUrl) return;

    try {
      if (isPlaying) {
        audioRef.current.pause();
        setIsPlaying(false);
      } else {
        setIsLoading(true);
        await audioRef.current.play();
        setIsPlaying(true);
        setIsLoading(false);
      }
    } catch (err) {
      console.error("Playback error:", err);
      setError("Playback failed. Please try again.");
      setIsLoading(false);
      setIsPlaying(false);
    }
  };

  // Handle time update
  const handleTimeUpdate = () => {
    if (audioRef.current) {
      setCurrentTime(audioRef.current.currentTime);
    }
  };

  // Handle metadata loaded (duration available)
  const handleLoadedMetadata = () => {
    if (audioRef.current) {
      setDuration(audioRef.current.duration);
    }
  };

  // Handle seek (user clicks on progress bar)
  const handleSeek = (e: React.MouseEvent<HTMLDivElement>) => {
    if (!audioRef.current) return;
    
    const progressBar = e.currentTarget;
    const rect = progressBar.getBoundingClientRect();
    const clickX = e.clientX - rect.left;
    const percentage = clickX / rect.width;
    const newTime = percentage * duration;
    
    audioRef.current.currentTime = newTime;
    setCurrentTime(newTime);
  };

  // Handle volume change
  const handleVolumeChange = (e: React.ChangeEvent<HTMLInputElement>) => {
    const newVolume = parseFloat(e.target.value);
    setVolume(newVolume);
    if (audioRef.current) {
      audioRef.current.volume = newVolume;
    }
  };

  // Handle track end
  const handleEnded = () => {
    setIsPlaying(false);
    setCurrentTime(0);
    if (audioRef.current) {
      audioRef.current.currentTime = 0;
    }
  };

  // Auto-play when preview URL changes (optional)
  useEffect(() => {
    if (previewUrl && audioRef.current) {
      // Reset state
      setIsPlaying(false);
      setCurrentTime(0);
      setError(null);
      audioRef.current.load();
    }
  }, [previewUrl]);

  // Cleanup on unmount
  useEffect(() => {
    return () => {
      if (audioRef.current) {
        audioRef.current.pause();
      }
    };
  }, []);

  // If no preview URL available
  if (!previewUrl) {
    return (
      <div className="audio-player audio-player-unavailable">
        <div className="audio-player-content">
          <div className="track-info">
            <div className="track-name">{trackName}</div>
            <div className="artist-name">{artistName}</div>
          </div>
          <div className="preview-unavailable">
            ⚠️ Preview not available for this track
          </div>
          {onClose && (
            <button className="close-btn" onClick={onClose}>×</button>
          )}
        </div>
      </div>
    );
  }

  return (
    <div className="audio-player">
      <audio
        ref={audioRef}
        src={previewUrl}
        onTimeUpdate={handleTimeUpdate}
        onLoadedMetadata={handleLoadedMetadata}
        onEnded={handleEnded}
        onError={() => setError("Failed to load audio")}
      />

      <div className="audio-player-content">
        {/* Track Info */}
        <div className="track-info">
          <div className="track-name">{trackName}</div>
          <div className="artist-name">{artistName}</div>
        </div>

        {/* Controls */}
        <div className="player-controls">
          {/* Play/Pause Button */}
          <button 
            className="play-pause-btn" 
            onClick={togglePlayPause}
            disabled={isLoading || !!error}
          >
            {isLoading ? (
              <span className="spinner">⟳</span>
            ) : isPlaying ? (
              <span>⏸</span>
            ) : (
              <span>▶</span>
            )}
          </button>

          {/* Progress Bar */}
          <div className="progress-container">
            <span className="time-display">{formatTime(currentTime)}</span>
            <div 
              className="progress-bar" 
              onClick={handleSeek}
            >
              <div 
                className="progress-fill" 
                style={{ width: `${(currentTime / duration) * 100}%` }}
              />
            </div>
            <span className="time-display">{formatTime(duration)}</span>
          </div>

          {/* Volume Control */}
          <div className="volume-control">
            <span className="volume-icon">
              {volume === 0 ? "🔇" : volume < 0.5 ? "🔉" : "🔊"}
            </span>
            <input
              type="range"
              min="0"
              max="1"
              step="0.1"
              value={volume}
              onChange={handleVolumeChange}
              className="volume-slider"
            />
          </div>
        </div>

        {/* Error Message */}
        {error && <div className="error-message">{error}</div>}

        {/* Close Button */}
        {onClose && (
          <button className="close-btn" onClick={onClose}>×</button>
        )}

        {/* Preview Badge */}
        <div className="preview-badge">30s Preview</div>
      </div>
    </div>
  );
}


