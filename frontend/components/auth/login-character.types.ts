export type LoginCharacterMood =
  | "idle"
  | "curious"
  | "cover"
  | "happy"
  | "nod"
  | "concerned"
  | "celebrate"
  | "angry";

export type CursorGaze = {
  x: number;
  y: number;
  active: boolean;
};

export type LoginCharacterFeedback = "invalid" | "failure" | "success";

export const LOGIN_CHARACTER_FEEDBACK_EVENT = "login-character-feedback";

export function announceLoginCharacterFeedback(feedback: LoginCharacterFeedback) {
  document.dispatchEvent(
    new CustomEvent<LoginCharacterFeedback>(LOGIN_CHARACTER_FEEDBACK_EVENT, {
      detail: feedback,
    }),
  );
}
