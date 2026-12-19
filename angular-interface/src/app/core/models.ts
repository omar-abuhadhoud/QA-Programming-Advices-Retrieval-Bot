/** Shapes returned by POST /questions/ask (see app/schemas.py). */
export interface AskResult {
  result_id: number;
  interval_id: number;
  rank: number;
  question: string;
  video_title: string;
  youtube_video_id: string;
  start_seconds: number;
  end_seconds: number | null;
  url: string;
}

export interface AskResponse {
  results: AskResult[];
  message: string | null;
}

/** One question and what came back for it. */
export interface ChatTurn {
  id: string;
  question: string;
  askedAt: number;
  status: 'pending' | 'done' | 'error';
  results: AskResult[];
  /** Backend message (no match, provider down) or a client-side error. */
  message: string | null;
}

export interface ChatSession {
  id: string;
  title: string;
  createdAt: number;
  updatedAt: number;
  turns: ChatTurn[];
}

export type Theme = 'dark' | 'light';
