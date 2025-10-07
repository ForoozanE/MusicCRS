import React, { useEffect, useState } from "react";
import PlaylistCover from "./PlaylistCover";

export default function PlaylistGallery({
  playlists,
  current,
  onPreview,
  onSwitch,
}: {
  playlists: string[];
  current: string;
  onPreview: (name: string) => Promise<{ artist: string; title: string }[]>;
  onSwitch: (name: string) => void;
}) {
  const [previews, setPreviews] = useState<Record<string, { artist: string; title: string }[]>>({});

  useEffect(() => {
    let cancelled = false;
    async function load(name: string) {
      if (previews[name]) return;
      const items = await onPreview(name);
      if (!cancelled) setPreviews((p) => ({ ...p, [name]: items }));
    }
    playlists.forEach(load);
    return () => {
      cancelled = true;
    };
  }, [playlists]);

  return (
    <div className="row g-3 mt-3">
      {playlists.map((name) => (
        <div key={name} className="col-6 col-md-3">
          <button
            type="button"
            className="card w-100"
            style={{ background: "#181818", color: "#e6e6e6", cursor: "pointer", borderRadius: 12, border: "1px solid #2a2a2a" }}
            onClick={(e) => { e.preventDefault(); onSwitch(name); }}
          >
            <div className="card-body">
              <div className="d-flex justify-content-center mb-2">
                <PlaylistCover playlistName={name} items={previews[name] || []} size={120} />
              </div>
              <div className="text-center fw-semibold" style={{ whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>
                {name}
                {name === current ? " • current" : ""}
              </div>
            </div>
          </button>
        </div>
      ))}
    </div>
  );
}


