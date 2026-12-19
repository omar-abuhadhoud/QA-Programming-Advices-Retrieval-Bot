/** Shapes the backend returns (see backend/api/schemas.py). */
export interface ChatSource {
  interval_id: number;
  question: string;
  video_title: string;
  url: string;
  start_seconds: number;
  semantic_score: number;
}

export interface ChatResponse {
  session_id: number;
  answer: string;
  sources: ChatSource[];
}

export interface ApiSession {
  id: number;
  title: string | null;
  created_at: string;
  last_active_at: string;
}

export interface ApiTurn {
  id: number;
  question: string;
  answer: string;
  sources?: ChatSource[];
  created_at: string;
}

export interface TurnsPage {
  /** Oldest first. */
  turns: ApiTurn[];
  /** Pass as `before` to load older turns; null when there are none. */
  next_before: number | null;
}

/** One question and what came back for it. */
export interface ChatTurn {
  /** Server id for history, stable local id for messages sent in this visit. */
  id: string;
  question: string;
  status: 'pending' | 'done' | 'error';
  answer: string | null;
  sources: ChatSource[];
  /** A client-side error message. */
  message: string | null;
}

export interface SessionSummary {
  updatedAt: number;
  id: number;
  title: string;
}

export interface ChatSession extends SessionSummary {
  loading: boolean;
  loadError: boolean;
  turns: ChatTurn[];
  /** Whether its saved turns were fetched yet. */
  loaded: boolean;
  /** Cursor for older turns; null when everything is shown. */
  nextBefore: number | null;
}

export type Theme = 'dark' | 'light';
