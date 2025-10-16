import React, { useEffect, useMemo, useState } from "react";
import "./PlaylistPanel.css";
import PlaylistCover from "./PlaylistCover";

export default function PlaylistPanel({
  items,
  playlistName = "Playlist",
  onAdd,
  onRemove,
  onClear,
  onRefresh,
  onCreate,
  onSwitch,
  onDelete,
  playlists = [],
}: {
  items: { artist: string; title: string }[];
  playlistName?: string;
  onAdd: (artist: string, title: string) => void;
  onRemove: (artist: string, title: string) => void;
  onClear: () => void;
  onRefresh: () => void;
  onCreate: (name: string) => void;
  onSwitch: (name: string) => void;
  onDelete: (name: string) => void;
  playlists?: string[];
}) {
  const [artist, setArtist] = useState("");
  const [title, setTitle] = useState("");
  const [artCache, setArtCache] = useState<Record<string, string | null>>({});
  
  // R3.6: Audio player state
  const [currentlyPlaying, setCurrentlyPlaying] = useState<{ artist: string; title: string } | null>(null);
  const [previewUrl, setPreviewUrl] = useState<string | null>(null);
  const [loadingPreview, setLoadingPreview] = useState<string | null>(null);
  const audioRef = React.useRef<HTMLAudioElement>(null);

  const canAdd = useMemo(() => artist.trim() !== "" && title.trim() !== "", [artist, title]);

  // R3.6: Function to fetch preview URL and play directly from cover
  const handlePlayTrack = async (trackArtist: string, trackTitle: string) => {
    const trackKey = `${trackArtist}:${trackTitle}`;
    
    // If already playing this track, pause it
    if (currentlyPlaying?.artist === trackArtist && currentlyPlaying?.title === trackTitle) {
      if (audioRef.current) {
        audioRef.current.pause();
      }
      setCurrentlyPlaying(null);
      setPreviewUrl(null);
      return;
    }

    // Set loading state
    setLoadingPreview(trackKey);
    
    try {
      // Call backend API to get preview URL
      const apiUrl = `http://127.0.0.1:5000/api/track/preview?artist=${encodeURIComponent(trackArtist)}&title=${encodeURIComponent(trackTitle)}`;
      const response = await fetch(apiUrl);
      const data = await response.json();
      
      if (data.found && data.preview_url) {
        setCurrentlyPlaying({ artist: trackArtist, title: trackTitle });
        setPreviewUrl(data.preview_url);
        
        // Play audio directly
        if (audioRef.current) {
          audioRef.current.src = data.preview_url;
          audioRef.current.play().catch(err => {
            console.error("Playback error:", err);
            alert("Failed to play audio. Please try again.");
          });
        }
      } else {
        alert("Preview not available for this track");
      }
    } catch (error) {
      console.error("Error fetching preview URL:", error);
      alert("Failed to load preview. Please try again.");
    } finally {
      setLoadingPreview(null);
    }
  };

  useEffect(() => {
    let cancelled = false;
    async function fetchArt(artistName: string, trackTitle: string) {
      const key = `${artistName} - ${trackTitle}`;
      if (artCache[key] !== undefined) return; // already fetched
      try {
        const query = encodeURIComponent(`${artistName} ${trackTitle}`);
        const res = await fetch(`https://itunes.apple.com/search?term=${query}&entity=song&limit=1`);
        const data = await res.json();
        const url: string | undefined = data?.results?.[0]?.artworkUrl100 || data?.results?.[0]?.artworkUrl60;
        if (!cancelled) {
          setArtCache((prev) => ({ ...prev, [key]: url ?? null }));
        }
      } catch (_) {
        if (!cancelled) {
          setArtCache((prev) => ({ ...prev, [key]: null }));
        }
      }
    }
    items.forEach(({ artist, title }) => fetchArt(artist, title));
    return () => {
      cancelled = true;
    };
  }, [items, artCache]);

  return (
    <div className="playlist-panel card" style={{ borderRadius: 12 }}>
      <div className="card-body">
        {/* Header like Spotify: cover on left, title and actions on right */}
        <div className="d-flex align-items-center mb-3" style={{ gap: 16 }}>
          <PlaylistCover key={playlistName} playlistName={playlistName} items={items} size={140} />
          <div className="flex-grow-1">
            <div className="text-uppercase text-muted" style={{ fontSize: 12 }}>Playlist</div>
            <div style={{ fontSize: 28, fontWeight: 800, lineHeight: 1.15 }}>{playlistName}</div>
            <div className="mt-2 d-flex" style={{ gap: 8 }}>
              <button className="btn btn-success btn-sm" onClick={onRefresh}>
                Refresh
              </button>
              <button className="btn btn-outline-danger btn-sm" onClick={onClear}>
                Clear
              </button>
              <div className="d-flex" style={{ gap: 6, marginLeft: 8 }}>
                <select
                  className="form-select form-select-sm"
                  value={playlistName}
                  onChange={(e) => onSwitch(e.target.value)}
                  style={{ background: '#1f1f1f', color: '#e6e6e6', borderColor: '#2a2a2a', width: 160 }}
                >
                  {([playlistName, ...playlists.filter((p) => p !== playlistName)]).filter((v, i, a) => a.indexOf(v) === i).map((n) => {
                    return (
                      <option key={n} value={n}>{n}</option>
                    );
                  })}
                </select>
                <button title="Create playlist" className="btn btn-outline-light btn-sm" onClick={() => {
                  const name = window.prompt('New playlist name?');
                  if (name && name.trim()) onCreate(name.trim());
                }}>+</button>
                {playlistName !== 'default' && (
                  <button
                    title="Delete playlist"
                    className="btn btn-outline-light btn-sm"
                    onClick={() => onDelete(playlistName)}
                  >
                    Delete
                  </button>
                )}
              </div>
            </div>
          </div>
        </div>

        {/* Add track row */}
        <div className="mb-3">
          <div className="d-flex align-items-end" style={{ gap: 8 }}>
            <div className="flex-grow-1">
              <label className="form-label">Artist</label>
              <input
                type="text"
                className="form-control"
                placeholder="e.g. Missy Elliott"
                value={artist}
                onChange={(e) => setArtist(e.target.value)}
              />
            </div>
            <div className="flex-grow-1">
              <label className="form-label">Title</label>
              <input
                type="text"
                className="form-control"
                placeholder="e.g. Lose Control (feat. Ciara & Fat Man Scoop)"
                value={title}
                onChange={(e) => setTitle(e.target.value)}
              />
            </div>
            <div>
              <button
                className="btn btn-primary"
                disabled={!canAdd}
                onClick={() => {
                  if (canAdd) {
                    onAdd(artist.trim(), title.trim());
                    setArtist("");
                    setTitle("");
                  }
                }}
              >
                Add
              </button>
            </div>
          </div>
        </div>

        {/* Table */}
        {items.length === 0 ? (
          <div className="text-muted">No tracks in playlist.</div>
        ) : (
          <div className="playlist-table-scroll">
            <table className="table align-middle">
              <thead>
                <tr>
                  <th style={{ width: 40, color: "#6c757d", fontWeight: 600 }}>#</th>
                  <th style={{ width: 56 }}></th>
                  <th style={{ color: "#6c757d", fontWeight: 600 }}>Title</th>
                  <th style={{ color: "#6c757d", fontWeight: 600 }}>Artist</th>
                  <th style={{ width: 90 }}></th>
                </tr>
              </thead>
              <tbody>
                {items.map(({ artist, title }, idx) => {
                  const key = `${artist} - ${title}`;
                  const art = artCache[key];
                  const trackKey = `${artist}:${title}`;
                  const isPlaying = currentlyPlaying?.artist === artist && currentlyPlaying?.title === title;
                  const isLoading = loadingPreview === trackKey;
                  
                  return (
                    <tr key={`${artist}-${title}-${idx}`} className="playlist-row">
                      {/* Track Number or Animated Equalizer */}
                      <td className="text-muted track-number-cell">
                        {isPlaying ? (
                          <div className="equalizer">
                            <span className="bar"></span>
                            <span className="bar"></span>
                            <span className="bar"></span>
                          </div>
                        ) : (
                          <span className="track-number">{idx + 1}</span>
                        )}
                      </td>
                      
                      {/* Album Cover with Play Button */}
                      <td>
                        <div 
                          style={{ 
                            position: "relative", 
                            width: 40, 
                            height: 40,
                            cursor: "pointer"
                          }}
                          className="album-cover-container"
                          onClick={() => handlePlayTrack(artist, title)}
                        >
                          {art ? (
                            <img src={art} alt="art" style={{ width: 40, height: 40, borderRadius: 4, objectFit: "cover" }} />
                          ) : (
                            <div style={{ width: 40, height: 40, borderRadius: 4, background: "#2a2a2a" }} />
                          )}
                          {/* Play/Pause overlay button */}
                          <div 
                            className={`play-overlay ${isPlaying ? "playing" : ""}`}
                            style={{
                              position: "absolute",
                              top: 0,
                              left: 0,
                              width: "100%",
                              height: "100%",
                              display: "flex",
                              alignItems: "center",
                              justifyContent: "center",
                              borderRadius: 4,
                              backgroundColor: "rgba(0, 0, 0, 0.6)",
                              opacity: isPlaying ? 1 : 0,
                              transition: "opacity 0.2s ease"
                            }}
                          >
                            <div style={{
                              width: 24,
                              height: 24,
                              borderRadius: "50%",
                              backgroundColor: "#1db954",
                              display: "flex",
                              alignItems: "center",
                              justifyContent: "center",
                              color: "white",
                              fontSize: 12,
                              fontWeight: "bold"
                            }}>
                              {isLoading ? "⟳" : isPlaying ? "⏸" : "▶"}
                            </div>
                          </div>
                        </div>
                      </td>
                      
                      {/* Track Title - Green when playing */}
                      <td className={`fw-semibold ${isPlaying ? "track-playing" : ""}`}>
                        {title}
                      </td>
                      
                      {/* Artist Name */}
                      <td className="text-muted">{artist}</td>
                      
                      {/* Actions - Remove button */}
                      <td>
                        <button 
                          className="btn btn-sm btn-outline-danger" 
                          onClick={() => onRemove(artist, title)}
                        >
                          Remove
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}

        {/* R3.6: Hidden audio element for playback - plays directly from cover button */}
        <audio 
          ref={audioRef} 
          onEnded={() => {
            setCurrentlyPlaying(null);
            setPreviewUrl(null);
          }}
          style={{ display: 'none' }}
        />
      </div>
    </div>
  );
}


