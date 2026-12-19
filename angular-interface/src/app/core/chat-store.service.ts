import { Injectable, computed, inject, signal } from '@angular/core';

import { ChatApi } from './chat-api.service';
import { ApiSession, ApiTurn, ChatSession, ChatTurn } from './models';

const SEND_ERROR = 'صار خطأ وما قدرنا نجيب الجواب. جرّب مرة ثانية.';

/** Chat sessions and turns, read from and saved by the backend. */
@Injectable({ providedIn: 'root' })
export class ChatStore {
  private readonly api = inject(ChatApi);

  readonly sessions = signal<ChatSession[]>([]);
  readonly sessionsError = signal(false);
  readonly activeId = signal<number | null>(null);
  readonly loadingTurns = signal(false);
  /** Turns of a new chat whose session the backend has not created yet. */
  private readonly draft = signal<ChatTurn[]>([]);

  readonly activeSession = computed<ChatSession | null>(() => {
    const id = this.activeId();
    if (id === null) {
      const turns = this.draft();
      return turns.length ? { id: -1, title: '', updatedAt: Date.now(), turns, loaded: true, nextBefore: null } : null;
    }
    return this.sessions().find((session) => session.id === id) ?? null;
  });
  readonly isAsking = computed(
    () => this.activeSession()?.turns.some((turn) => turn.status === 'pending') ?? false
  );

  constructor() {
    this.loadSessions();
  }

  loadSessions(): void {
    this.sessionsError.set(false);
    this.api.sessions().subscribe({
      next: (sessions) => this.sessions.set(sessions.map(toSession)),
      error: () => this.sessionsError.set(true)
    });
  }

  startNew(): void {
    this.activeId.set(null);
    this.draft.set([]);
  }

  select(id: number): void {
    this.activeId.set(id);
    const session = this.sessions().find((item) => item.id === id);
    if (session && !session.loaded) {
      this.loadTurns(id, null);
    }
  }

  loadOlder(): void {
    const session = this.activeSession();
    if (session && session.nextBefore !== null && !this.loadingTurns()) {
      this.loadTurns(session.id, session.nextBefore);
    }
  }

  ask(rawQuestion: string): void {
    const question = rawQuestion.trim();
    if (!question || this.isAsking()) {
      return;
    }

    const sessionId = this.activeId();
    const turn: ChatTurn = {
      id: crypto.randomUUID(),
      question,
      status: 'pending',
      answer: null,
      sources: [],
      message: null
    };
    if (sessionId === null) {
      this.draft.update((turns) => [...turns.filter((item) => item.status !== 'error'), turn]);
    } else {
      this.updateSession(sessionId, (session) => ({ ...session, turns: [...session.turns, turn] }));
    }

    this.api.send(question, sessionId).subscribe({
      next: (response) => {
        const done: ChatTurn = { ...turn, status: 'done', answer: response.answer, sources: response.sources };
        if (sessionId === null) {
          const created: ChatSession = {
            id: response.session_id,
            title: question,
            updatedAt: Date.now(),
            turns: [done],
            loaded: true,
            nextBefore: null
          };
          this.sessions.update((sessions) => [created, ...sessions]);
          this.activeId.set(created.id);
          this.draft.set([]);
        } else {
          this.updateSession(sessionId, (session) => ({
            ...session,
            updatedAt: Date.now(),
            turns: session.turns.map((item) => (item.id === turn.id ? done : item))
          }));
        }
      },
      error: () => {
        const failed: ChatTurn = { ...turn, status: 'error', message: SEND_ERROR };
        if (sessionId === null) {
          this.draft.update((turns) => turns.map((item) => (item.id === turn.id ? failed : item)));
        } else {
          this.updateSession(sessionId, (session) => ({
            ...session,
            turns: session.turns.map((item) => (item.id === turn.id ? failed : item))
          }));
        }
      }
    });
  }

  private loadTurns(sessionId: number, before: number | null): void {
    this.loadingTurns.set(true);
    this.api.turns(sessionId, before).subscribe({
      next: (page) => {
        this.loadingTurns.set(false);
        this.updateSession(sessionId, (session) => ({
          ...session,
          loaded: true,
          nextBefore: page.next_before,
          // An older page goes above the turns already shown.
          turns: [...page.turns.map(toTurn), ...session.turns]
        }));
      },
      error: () => {
        this.loadingTurns.set(false);
        this.updateSession(sessionId, (session) => ({
          ...session,
          turns: [
            ...session.turns,
            {
              id: crypto.randomUUID(),
              question: '',
              status: 'error',
              answer: null,
              sources: [],
              message: 'ما قدرنا نحمّل هاي المحادثة. جرّب مرة ثانية.'
            }
          ]
        }));
      }
    });
  }

  private updateSession(id: number, change: (session: ChatSession) => ChatSession): void {
    this.sessions.update((sessions) => sessions.map((session) => (session.id === id ? change(session) : session)));
  }
}

function toSession(session: ApiSession): ChatSession {
  return {
    id: session.id,
    title: session.title ?? 'محادثة بدون عنوان',
    updatedAt: Date.parse(session.last_active_at),
    turns: [],
    loaded: false,
    nextBefore: null
  };
}

function toTurn(turn: ApiTurn): ChatTurn {
  return { id: String(turn.id), question: turn.question, status: 'done', answer: turn.answer, sources: [], message: null };
}
