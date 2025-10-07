// export type ChatMessageButton = {
//   title: string;
//   payload: string;
//   button_type: string;
// };

// export type ChatMessageAttachment = {
//   type: string;
//   payload: {
//     images?: string[];
//     buttons?: ChatMessageButton[];
//   };
// };

// export type ChatMessage = {
//   attachments?: ChatMessageAttachment[];
//   text?: string;
//   intent?: string;
// };

// export type AgentMessage = {
//   recipient: string;
//   message: ChatMessage;
//   info?: string;
// };

// export type UserMessage = {
//   message: string;
// };


export type ChatMessageButton = {
  title: string;
  payload: string;
  button_type: string;
};

export type ChatMessageAttachment = {
  type: string;
  payload: {
    images?: string[];
    buttons?: ChatMessageButton[];
  };
};

// Dialogue act definitions
export type DialogueActAnnotation = {
  slot: string;
  value: string;
};

export type DialogueAct = {
  intent: string;
  annotations: DialogueActAnnotation[];
};

// Updated ChatMessage type
export type ChatMessage = {
  attachments?: ChatMessageAttachment[];
  text?: string;
  intent?: string;
  dialogue_acts?: DialogueAct[]; // <-- added optional field
};

export type AgentMessage = {
  recipient: string;
  message: ChatMessage;
  info?: string;
};

export type UserMessage = {
  message: string;
};
