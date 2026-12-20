// The English catalog defines the message keys. Every other catalog has the
// type Messages, so a key that one locale lacks is a type error. A name in
// braces is a placeholder that `fill` replaces.
export const en = {
  appName: "Dogear",

  checkingTitle: "Just a moment",
  serverChecking: "Connecting…",
  serverUnreachable: "The app cannot reach its server. It keeps trying.",
  tryAgainLater: "The app cannot reach its server. Wait a moment and try again.",

  signInTitle: "Sign in",
  accountName: "Name",
  password: "Password",
  signInAction: "Sign in",
  signInWaiting: "Signing in…",
  greeting: "Hello, {name}!",
  signOutAction: "Sign out",
  signOutFailed: "Signing out did not work. Wait a moment and try again.",

  booksTitle: "Books",
  booksLoading: "Getting the books…",
  booksUnreachable: "The app cannot get the books right now. It keeps trying.",
  booksNone: "There are no books yet. Add the book you are reading.",
  startReading: "Start reading",
  startReadingBook: "Start reading {title}",
  addBookTitle: "Add a book",
  bookTitle: "Title",
  bookLanguage: "Language",
  bookPageCount: "Number of pages (you can skip this)",
  addBookAction: "Add book",
  addBookWaiting: "Adding the book…",
  bookAdded: "The book is added.",
  languageNl: "Dutch",
  languageEn: "English",
  languageFr: "French",
  languageDe: "German",

  readingTitle: "You are reading",
  readingTime: "Reading time",
  stopReadingAction: "Stop reading",

  summaryTitle: "What did you read?",
  readingTimeWas: "Your reading time: {time}",
  summaryLabel: "Say in your own words what happened.",
  submitSummaryAction: "Hand in",

  submittedTitle: "Well done!",
  summarySaved: "Your summary is saved.",
  assessmentAwaited: "Your score is on its way…",
  assessmentScore: "Your score: {score} out of 100.",
  backToBooksAction: "Back to the books",

  noticesLabel: "Messages",
  unsentNotice: "Saved on this device. The app sends it as soon as it can.",
  dismissAction: "OK",
  faultDefect: "Something went wrong in the app.",
  faultStorage: "This device cannot save what you do right now. Keep this page open.",
  faultStoredValue: "The app could not read what it saved on this device before, so it starts without it.",
  reloadAction: "Reload the page",

  rejectionRequestMalformed: "Something went wrong. That did not work.",
  rejectionCredentials: "That name or password is not right. Try again.",
  rejectionBookTitleBlank: "Type the title of the book.",
  rejectionBookTitleTooLong: "That title is too long. Make it shorter.",
  rejectionBookPageCount: "That number of pages cannot be right. Check it.",
  rejectionBookUnknown: "The app does not know this book, so your reading session is not saved.",
  rejectionLanguage: "Choose the language of the book.",
  rejectionReadingSessionUnknown: "The app could not find your reading session, so it is not saved.",
  rejectionReadingSessionConflict: "This reading session was saved before, in another way. The first one counts.",
  rejectionReadingSessionNotReading: "You had already stopped this reading session.",
  rejectionReadingSessionNotAwaitingSummary: "This reading session cannot take a summary now.",
  rejectionStoppedBeforeStart: "The clock of this device is wrong, so your reading time is not saved.",
  rejectionSummaryBlank: "Your summary is empty. Write what you read.",
  rejectionSummaryTooLong: "Your summary is too long. Make it shorter.",
  rejectionSummaryBeforeStop: "The clock of this device is wrong, so your summary is not saved.",
} as const;

export type MessageKey = keyof typeof en;
export type Messages = Readonly<Record<MessageKey, string>>;
