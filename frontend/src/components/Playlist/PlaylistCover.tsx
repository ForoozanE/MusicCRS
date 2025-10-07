import React, { useEffect, useMemo, useRef, useState } from "react";

function stringHash(input: string): number {
  let hash = 0;
  for (let i = 0; i < input.length; i++) {
    hash = (hash << 5) - hash + input.charCodeAt(i);
    hash |= 0;
  }
  return Math.abs(hash);
}

function pickColors(seed: string): [string, string] {
  const h = stringHash(seed);
  const hue1 = h % 360;
  const hue2 = (h * 7) % 360;
  return [`hsl(${hue1} 70% 45%)`, `hsl(${hue2} 70% 45%)`];
}

function getInitials(name: string): string {
  const parts = name
    .trim()
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 3);
  if (parts.length === 0) return "PL";
  return parts.map((p) => p[0]!.toUpperCase()).join("");
}

export default function PlaylistCover({
  playlistName,
  items,
  size = 200,
  className,
}: {
  playlistName: string;
  items: { artist: string; title: string }[];
  size?: number;
  className?: string;
}) {
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const [artUrl, setArtUrl] = useState<string | null>(null);

  const seed = useMemo(() => {
    const titles = items.map((i) => i.title).join("|");
    return `${playlistName}|${titles}`;
  }, [playlistName, items]);

  // Try to fetch an album artwork for the first track via a public API (iTunes Search)
  // Reset artwork when switching playlists to avoid stale image while fetching
  useEffect(() => {
    setArtUrl(null);
  }, [playlistName]);

  useEffect(() => {
    let ignore = false;
    async function fetchArt() {
      if (items.length === 0) {
        if (!ignore) setArtUrl(null);
        return;
      }
      const first = items[0];
      const query = encodeURIComponent(`${first.artist} ${first.title}`);
      try {
        const res = await fetch(`https://itunes.apple.com/search?term=${query}&entity=song&limit=1`);
        const data = await res.json();
        const url: string | undefined = data?.results?.[0]?.artworkUrl100 || data?.results?.[0]?.artworkUrl60;
        if (!ignore) setArtUrl(url ?? null);
      } catch (_) {
        if (!ignore) setArtUrl(null);
      }
    }
    fetchArt();
    return () => {
      ignore = true;
    };
  }, [items, playlistName]);

  useEffect(() => {
    const canvas = canvasRef.current;
    if (!canvas) return;
    canvas.width = size;
    canvas.height = size;
    const ctx = canvas.getContext("2d");
    if (!ctx) return;

    const [c1, c2] = pickColors(seed);

    // Background gradient
    const grad = ctx.createLinearGradient(0, 0, size, size);
    grad.addColorStop(0, c1);
    grad.addColorStop(1, c2);
    ctx.fillStyle = grad;
    ctx.fillRect(0, 0, size, size);

    // Subtle overlay pattern
    ctx.fillStyle = "rgba(255,255,255,0.08)";
    for (let i = 0; i < 8; i++) {
      const r = ((i + 1) * size) / 16;
      ctx.beginPath();
      ctx.arc(size * 0.75, size * 0.25, r, 0, Math.PI * 2);
      ctx.fill();
    }

    // Initials circle
    ctx.beginPath();
    ctx.arc(size / 2, size / 2, size * 0.32, 0, Math.PI * 2);
    ctx.fillStyle = "rgba(0,0,0,0.2)";
    ctx.fill();

    // Initials text
    const initials = getInitials(playlistName || "Playlist");
    ctx.fillStyle = "white";
    ctx.font = `bold ${Math.floor(size * 0.22)}px Arial, Helvetica, sans-serif`;
    ctx.textAlign = "center";
    ctx.textBaseline = "middle";
    ctx.fillText(initials, size / 2, size / 2);

    // Title strip
    ctx.fillStyle = "rgba(0,0,0,0.35)";
    ctx.fillRect(0, size - 44, size, 44);
    ctx.fillStyle = "white";
    ctx.font = `600 14px Arial, Helvetica, sans-serif`;
    ctx.textAlign = "left";
    ctx.textBaseline = "middle";
    const title = playlistName || "Playlist";
    ctx.fillText(title, 12, size - 22);
  }, [seed, size, playlistName]);

  return (
    <div className={className}>
      {artUrl ? (
        <img src={artUrl} alt="Cover" style={{ width: size, height: size, borderRadius: 12, objectFit: 'cover' }} />
      ) : (
        <canvas ref={canvasRef} style={{ width: size, height: size, borderRadius: 12 }} />
      )}
    </div>
  );
}


