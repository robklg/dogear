// The English catalog defines the message keys. Every other catalog has the
// type Messages, so a key that one locale lacks is a type error.
export const en = {
  appName: "Dogear",
  serverChecking: "Connecting…",
  serverReady: "Ready to read.",
  serverUnreachable: "The app cannot reach its server.",
} as const;

export type MessageKey = keyof typeof en;
export type Messages = Readonly<Record<MessageKey, string>>;
