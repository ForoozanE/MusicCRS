import React, { useState } from "react";
import ChatBox from "./ChatBox";
import PlaylistPanel from "../Playlist/PlaylistPanel";
import PlaylistGallery from "../Playlist/PlaylistGallery";
import { useSocket } from "../../contexts/SocketContext"; // ✅ import socket context

export default function MainLayout() {
  const [playlistItems, setPlaylistItems] = useState<{ artist: string; title: string }[]>([]);
  const [playlistName, setPlaylistName] = useState<string>("default");
  const [playlists, setPlaylists] = useState<string[]>([]);

  // ✅ useSocket gives us the backend link
  const { sendMessage } = useSocket();

  // --- Playlist action handlers ---
    const handleAdd = (artist: string, title: string) => {
    const cmd = `/add ${artist} : ${title}`;
    sendMessage({ message: cmd });
    };

  const handleRemove = (artist: string, title: string) => {
    const cmd = `/remove ${artist} : ${title}`;
    sendMessage({ message: cmd });
  };

  const handleClear = () => {
    const cmd = "/clear_playlist";
    sendMessage({ message: cmd });
    setPlaylistItems([]);
  };

  const handleRefresh = () => {
    sendMessage({ message: "/view_playlist" });
  };

  const handleCreate = (name: string) => {
    sendMessage({ message: `/create_playlist ${name}` });
    sendMessage({ message: `/switch_playlist ${name}` });
    setPlaylistName(name);
    setPlaylists((prev) => Array.from(new Set([name, ...prev])));
    sendMessage({ message: "/view_playlist" });
  };

  const handleSwitch = (name: string) => {
    sendMessage({ message: `/switch_playlist ${name}` });
    setPlaylistName(name);
  };

  const handleDelete = (name: string) => {
    sendMessage({ message: `/delete_playlist ${name}` });
    setPlaylists((prev) => prev.filter((n) => n !== name));
    if (playlistName === name) setPlaylistName("default");
    sendMessage({ message: "/switch_playlist default" }); // backend will return the correct state
  };

  // --- Layout ---
  return (
    <div
      style={{
        width: "1200px",
        maxWidth: "100vw",
        margin: "0 auto",
        height: "100vh",
        display: "flex",
        flexDirection: "row",
        alignItems: "stretch",
        boxShadow: "0 0 16px #eee",
        background: "#fff",
        overflow: "hidden",
        borderRadius: "12px",
        gap: "16px",
      }}
    >
      {/* ChatBox (left) */}
      <div
        style={{
          flex: 1,
          minWidth: 0,
          borderRight: "1px solid #fafbfc",
          background: "#fff",
        }}
      >
        <ChatBox
          playlistItems={playlistItems}
          setPlaylistItems={setPlaylistItems}
          playlistName={playlistName}
          setPlaylistName={setPlaylistName}
          playlists={playlists}
          setPlaylists={setPlaylists}
        />
      </div>

      {/* PlaylistPanel + Gallery (right) */}
      <div style={{ flex: 1, minWidth: 0, background: "#fafbfc" }}>
        <PlaylistPanel
          items={playlistItems}
          playlistName={playlistName}
          playlists={playlists}
          onAdd={handleAdd}
          onRemove={handleRemove}
          onClear={handleClear}
          onRefresh={handleRefresh}
          onCreate={handleCreate}
          onSwitch={handleSwitch}
          onDelete={handleDelete}
        />
        {playlists.length > 0 && (
          <PlaylistGallery
            playlists={playlists}
            current={playlistName}
            onPreview={async (_name) => []}
            onSwitch={handleSwitch}
          />
        )}
      </div>
    </div>
  );
}
