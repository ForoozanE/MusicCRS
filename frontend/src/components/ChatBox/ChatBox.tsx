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

export default function ChatBox({
  playlistItems,
  setPlaylistItems,
  playlistName,
  setPlaylistName,
  playlists,
  setPlaylists,
}: {
  playlistItems: { artist: string; title: string }[];
  setPlaylistItems: React.Dispatch<
    React.SetStateAction<{ artist: string; title: string }[]>
  >;
  playlistName: string;
  setPlaylistName: React.Dispatch<React.SetStateAction<string>>;
  playlists: string[];
  setPlaylists: React.Dispatch<React.SetStateAction<string[]>>;
}) {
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
  const chatMessagesRef = useRef(chatMessages);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    startConversation();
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
      if (!message.text) return;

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
      try {
        if (message.dialogue_acts?.length) {
          message.dialogue_acts.forEach((act) => {
            const getSlot = (slotName: string) =>
              act.annotations?.find((a) => a.slot === slotName)?.value;

            const intent = act.intent;
            
            // Add song
            
            if (intent === "ADD_TRACK") {
              const artist = getSlot("artist");
              const title = getSlot("title");
              if (artist && title)
                setPlaylistItems((prev) => [{ artist, title }, ...prev]);

              // Remove song
            } else if (intent === "REMOVE_TRACK") {
              const artist = getSlot("artist");
              const title = getSlot("title");
              if (artist && title)
                setPlaylistItems((prev) =>
                  prev.filter(
                    (t) =>
                        !(
                          t.artist.toLowerCase() === artist.toLowerCase() &&
                          t.title.toLowerCase() === title.toLowerCase()
                        )
                  )
                );

              // Clear playlist
            } else if (intent === "CLEAR_PLAYLIST") {
              setPlaylistItems([]);

              // View playlist (update items and name)
            }
             else if (intent === "VIEW_PLAYLIST") {
              const name = getSlot("playlist");
              const tracks = act.annotations
                ?.filter((a) => a.slot === "track")
                .map((a) => {
                  const [artist, title] = a.value.split(":");
                  return { artist: artist.trim(), title: title.trim() };
                });
              
              if (name) setPlaylistName(name);
              if (tracks) setPlaylistItems(tracks);
              

              // Create playlist
            } else if (intent === "CREATE_PLAYLIST") {
              const name = getSlot("playlist");
              if (name) {
                setPlaylists((prev) => Array.from(new Set([name, ...prev])));
                setPlaylistName(name);

                sendMessage({ message: `/switch_playlist ${name}` });
                sendMessage({ message: "/list_playlists" });
              }

              // Switch playlist
            } else if (intent === "SWITCH_PLAYLIST") {
              const name = getSlot("playlist");
              if (name) {
                setPlaylistName(name);
                sendMessage({ message: `/view_playlist` });
              }

              // Delete playlist
            } else if (intent === "DELETE_PLAYLIST") {
              const name = getSlot("playlist");
              if (name) {
                setPlaylists((prev) => prev.filter((p) => p !== name));
                if (playlistName === name) {
                  setPlaylistName("default");
                  sendMessage({ message: "/view_playlist" });
                }
              }

              // List playlists
            } else if (intent === "LIST_PLAYLISTS") {
              const list = act.annotations
                ?.filter((a) => a.slot === "playlist")
                .map((a) => a.value);
              if (list && list.length > 0) setPlaylists(list);
            } else {
              // Unknown intent
            }
          });
        }
      } catch (err) {
        console.error("Error handling message:", err);
      }
    },
    [
      giveFeedback,
      chatMessagesRef,
      config,
      setPlaylistItems,
      setPlaylistName,
      setPlaylists,
    ]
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
            <div className="col-12">
              <div className="card-body-messages">
                {chatMessages}
                <div className="d-flex flex-wrap justify-content-between">
                  {chatButtons}
                </div>
              </div>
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
