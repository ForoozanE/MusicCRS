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

  const canAdd = useMemo(() => artist.trim() !== "" && title.trim() !== "", [artist, title]);

  // Prefetch album art for visible items using iTunes Search API (no key required)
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
          <div className="table-responsive">
            <table className="table align-middle">
              <thead>
                <tr>
                  <th style={{ width: 40, color: "#6c757d", fontWeight: 600 }}>#</th>
                  <th style={{ width: 56 }}></th>
                  <th style={{ color: "#6c757d", fontWeight: 600 }}>Title</th>
                  <th style={{ color: "#6c757d", fontWeight: 600 }}>Artist</th>
                  <th style={{ width: 80 }}></th>
                </tr>
              </thead>
              <tbody>
                {items.map(({ artist, title }, idx) => {
                  const key = `${artist} - ${title}`;
                  const art = artCache[key];
                  return (
                    <tr key={`${artist}-${title}-${idx}`}>
                      <td className="text-muted">{idx + 1}</td>
                      <td>
                        {art ? (
                          <img src={art} alt="art" style={{ width: 40, height: 40, borderRadius: 4, objectFit: "cover" }} />
                        ) : (
                          <div style={{ width: 40, height: 40, borderRadius: 4, background: "#2a2a2a" }} />
                        )}
                      </td>
                      <td className="fw-semibold">{title}</td>
                      <td className="text-muted">{artist}</td>
                      <td>
                        <button className="btn btn-sm btn-outline-danger" onClick={() => onRemove(artist, title)}>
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
      </div>
    </div>
  );
}


