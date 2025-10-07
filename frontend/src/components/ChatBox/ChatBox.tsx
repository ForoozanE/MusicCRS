import "./ChatBox.css";

import React, {
  useState,
  useEffect,
  useRef,
  useCallback,
  useContext,
} from "react";
import QuickReplyButton from "../QuickReply";
import { useSocket } from "../../contexts/SocketContext";
import { UserContext } from "../../contexts/UserContext";
import {
  MDBCard,
  MDBCardHeader,
  MDBCardBody,
  MDBIcon,
  MDBCardFooter,
} from "mdb-react-ui-kit";
import { AgentChatMessage, UserChatMessage } from "../ChatMessage";
import { ChatMessage } from "../../types";
import { ConfigContext } from "../../contexts/ConfigContext";
import PlaylistPanel from "../Playlist/PlaylistPanel";
import PlaylistGallery from "../Playlist/PlaylistGallery";

export default function ChatBox() {
  const { config } = useContext(ConfigContext);
  const { user } = useContext(UserContext);
  const {
    startConversation,
    sendMessage,
    quickReply,
    onMessage,
    onRestart,
    giveFeedback,
  } = useSocket();
  const [chatMessages, setChatMessages] = useState<JSX.Element[]>([]);
  const [chatButtons, setChatButtons] = useState<JSX.Element[]>([]);
  const [inputValue, setInputValue] = useState<string>("");
  const [playlistItems, setPlaylistItems] = useState<{ artist: string; title: string }[]>([]);
  const [playlistName, setPlaylistName] = useState<string>("default");
  const [playlists, setPlaylists] = useState<string[]>([]);
  const chatMessagesRef = useRef(chatMessages);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    startConversation();
    // Load initial playlist state and list of playlists
    sendMessage({ message: "/view_playlist" });
    sendMessage({ message: "/list_playlists" });
  }, [startConversation]);

  const updateMessages = (message: JSX.Element) => {
    chatMessagesRef.current = [...chatMessagesRef.current, message];
    setChatMessages(chatMessagesRef.current);
  };

  const handleInput = (e: React.FormEvent<HTMLFormElement>) => {
    e.preventDefault();
    if (inputValue.trim() === "") return;
    updateMessages(
      <UserChatMessage
        key={chatMessagesRef.current.length}
        message={inputValue}
      />
    );
    sendMessage({ message: inputValue });
    setInputValue("");
    if (inputRef.current) {
      inputRef.current.value = "";
    }
  };

  const handleQuickReply = useCallback(
    (message: string) => {
      updateMessages(
        <UserChatMessage
          key={chatMessagesRef.current.length}
          message={message}
        />
      );
      quickReply({ message: message });
    },
    [chatMessagesRef, quickReply]
  );

  const handelMessage = useCallback(
    (message: ChatMessage) => {
      if (!!message.text) {
        const image_url = message.attachments?.find(
          (attachment) => attachment.type === "images"
        )?.payload.images?.[0];
        updateMessages(
          <AgentChatMessage
            key={chatMessagesRef.current.length}
            feedback={config.useFeedback ? giveFeedback : null}
            message={message.text}
            image_url={image_url}
          />
        );

        // Try to keep playlist UI in sync when the agent returns /view_playlist
        // Expected HTML list in message.text; we extract "'Title' by Artist"
        try {
          if (message.text.includes("Playlist ")) {
            const regex = /<li>\s*'([^']+)'\s*by\s*([^<]+)<\/li>/g;
            const items: { artist: string; title: string }[] = [];
            let match: RegExpExecArray | null;
            while ((match = regex.exec(message.text)) !== null) {
              const title = match[1].trim();
              const artist = match[2].trim();
              items.push({ artist, title });
            }
            if (items.length > 0) {
              setPlaylistItems(items);
            } else if (message.text.includes("is empty")) {
              setPlaylistItems([]);
            }

            // Extract playlist name from "Playlist 'name':"
            const nameMatch = message.text.match(/Playlist\s+'([^']+)'\s*:/);
            if (nameMatch && nameMatch[1]) {
              setPlaylistName(nameMatch[1]);
            }
          } else if (message.text.includes("Playlists (current:")) {
            // Parse list of playlists from <ul><li>Name</li>...</ul>
            const regex = /<li>([^<]+)<\/li>/g;
            const names: string[] = [];
            let m: RegExpExecArray | null;
            while ((m = regex.exec(message.text)) !== null) names.push(m[1]);
            if (names.length > 0) setPlaylists(names);
          }
        } catch (_) {
          // Ignore parse errors; UI stays unchanged
        }
      }
    },
    [giveFeedback, chatMessagesRef, config]
  );

  const handleButtons = useCallback(
    (message: ChatMessage) => {
      const buttons = message.attachments?.find(
        (attachment) => attachment.type === "buttons"
      )?.payload.buttons;
      if (!!buttons && buttons.length > 0) {
        setChatButtons(
          buttons.map((button, index) => {
            return (
              <QuickReplyButton
                key={index}
                text={button.title}
                message={button.payload}
                click={handleQuickReply}
              />
            );
          })
        );
      } else {
        setChatButtons([]);
      }
    },
    [handleQuickReply]
  );

  useEffect(() => {
    onMessage((message: ChatMessage) => {
      handelMessage(message);
      handleButtons(message);
    });
  }, [onMessage, handleButtons, handelMessage]);

  useEffect(() => {
    onRestart(() => {
      setChatMessages([]);
      setChatButtons([]);
    });
  }, [onRestart]);

  return (
    <div className="chat-widget-content">
      <MDBCard
        id="chatBox"
        className="chat-widget-card"
        style={{ borderRadius: "15px" }}
      >
        <MDBCardHeader
          className="d-flex justify-content-between align-items-center p-3 bg-info text-white border-bottom-0"
          style={{
            borderTopLeftRadius: "15px",
            borderTopRightRadius: "15px",
          }}
        >
          <p className="mb-0 fw-bold">{config.name}</p>
          <p className="mb-0 fw-bold">{user?.username}</p>
        </MDBCardHeader>

        <MDBCardBody>
          <div className="row g-3">
            <div className="col-12 col-md-7">
              <div className="card-body-messages">
                {chatMessages}
                <div className="d-flex flex-wrap justify-content-between">
                  {chatButtons}
                </div>
              </div>
            </div>
            <div className="col-12 col-md-5">
              <PlaylistPanel
                items={playlistItems}
                playlistName={playlistName}
                playlists={playlists}
                onAdd={(artist, title) => {
                  const cmd = `/add ${artist} : ${title}`;
                  updateMessages(
                    <UserChatMessage
                      key={chatMessagesRef.current.length}
                      message={cmd}
                    />
                  );
                  sendMessage({ message: cmd });
                  // Optimistic update to immediately reflect selection and trigger cover fetch
                  setPlaylistItems((prev) => [{ artist, title }, ...prev]);
                  // Request canonical state from backend (validates DB presence)
                  sendMessage({ message: "/view_playlist" });
                }}
                onRemove={(artist, title) => {
                  const cmd = `/remove ${artist} : ${title}`;
                  updateMessages(
                    <UserChatMessage
                      key={chatMessagesRef.current.length}
                      message={cmd}
                    />
                  );
                  sendMessage({ message: cmd });
                  // Optimistic update; final state will sync on next /view_playlist
                  setPlaylistItems((prev) => prev.filter((t) => !(t.artist === artist && t.title === title)));
                  sendMessage({ message: "/view_playlist" });
                }}
                onClear={() => {
                  const cmd = "/clear_playlist";
                  updateMessages(
                    <UserChatMessage
                      key={chatMessagesRef.current.length}
                      message={cmd}
                    />
                  );
                  sendMessage({ message: cmd });
                  setPlaylistItems([]);
                  sendMessage({ message: "/view_playlist" });
                }}
                onRefresh={() => {
                  const cmd = "/view_playlist";
                  updateMessages(
                    <UserChatMessage
                      key={chatMessagesRef.current.length}
                      message={cmd}
                    />
                  );
                  sendMessage({ message: cmd });
                  sendMessage({ message: "/list_playlists" });
                }}
                onCreate={(name) => {
                  const cmd = `/create_playlist ${name}`;
                  updateMessages(
                    <UserChatMessage
                      key={chatMessagesRef.current.length}
                      message={cmd}
                    />
                  );
                  sendMessage({ message: cmd });
                  // switch to and view the newly created playlist explicitly
                  sendMessage({ message: `/switch_playlist ${name}` });
                  sendMessage({ message: `/view_playlist` });
                  sendMessage({ message: "/list_playlists" });
                  // Local optimistic update to dropdown
                  setPlaylistName(name);
                  setPlaylists((prev) => Array.from(new Set([name, ...prev])));
                }}
                onSwitch={(name) => {
                  const cmd = `/switch_playlist ${name}`;
                  updateMessages(
                    <UserChatMessage
                      key={chatMessagesRef.current.length}
                      message={cmd}
                    />
                  );
                  sendMessage({ message: cmd });
                  sendMessage({ message: "/view_playlist" });
                  sendMessage({ message: "/list_playlists" });
                  // Local update so the dropdown reflects selection immediately
                  setPlaylistName(name);
                }}
                onDelete={(name) => {
                  const cmd = `/delete_playlist ${name}`;
                  updateMessages(
                    <UserChatMessage
                      key={chatMessagesRef.current.length}
                      message={cmd}
                    />
                  );
                  sendMessage({ message: cmd });
                  sendMessage({ message: "/view_playlist" });
                  sendMessage({ message: "/list_playlists" });
                  setPlaylists((prev) => prev.filter((n) => n !== name));
                  if (playlistName === name) setPlaylistName("default");
                }}
              />

              {/* Gallery below the panel */}
              {playlists.length > 0 && (
                <PlaylistGallery
                  playlists={playlists}
                  current={playlistName}
                  onPreview={async (_name) => {
                    // Avoid overriding chat message handler; use generated cover only for preview
                    return [];
                  }}
                  onSwitch={(name) => {
                    const cmd = `/switch_playlist ${name}`;
                    updateMessages(
                      <UserChatMessage
                        key={chatMessagesRef.current.length}
                        message={cmd}
                      />
                    );
                    sendMessage({ message: cmd });
                    // Immediately fetch the new playlist content so cover and table update
                    sendMessage({ message: "/view_playlist" });
                    sendMessage({ message: "/list_playlists" });
                    // Local update so the dropdown reflects selection immediately
                    setPlaylistName(name);
                  }}
                />
              )}
            </div>
          </div>
        </MDBCardBody>
        <MDBCardFooter className="text-muted d-flex justify-content-start align-items-center p-2">
          <form className="d-flex flex-grow-1" onSubmit={handleInput}>
            <input
              type="text"
              className="form-control form-control-lg"
              id="ChatInput"
              onChange={(e) => setInputValue(e.target.value)}
              placeholder="Type message"
              ref={inputRef}
            ></input>
            <button type="submit" className="btn btn-link text-muted">
              <MDBIcon fas size="2x" icon="paper-plane" />
            </button>
          </form>
        </MDBCardFooter>
      </MDBCard>
    </div>
  );
}
