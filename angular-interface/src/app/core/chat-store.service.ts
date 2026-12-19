import { Injectable, computed, effect, inject, signal } from '@angular/core';

import { DemoAnswersService } from './demo-answers.service';
import { ChatSession, ChatTurn } from './models';

const SESSIONS_KEY = 'qa-chat.sessions';
const TITLE_LENGTH = 48;

/**
 * Chat sessions live in the browser (localStorage): the backend has no
 * session endpoints yet, so this store is the single source of truth.
 */
@Injectable({ providedIn: 'root' })
export class ChatStore {
  private readonly api = inject(DemoAnswersService);

  readonly sessions = signal<ChatSession[]>(this.load());
  readonly activeId = signal<string | null>(null);

  readonly activeSession = computed(
    () => this.sessions().find((session) => session.id === this.activeId()) ?? null
  );
  readonly isAsking = computed(
    () => this.activeSession()?.turns.some((turn) => turn.status === 'pending') ?? false
  );

  constructor() {
    effect(() => {
      // Pending turns are not saved: a reload would leave them spinning forever.
      const settled = this.sessions().map((session) => ({
        ...session,
        turns: session.turns.filter((turn) => turn.status !== 'pending')
      }));
      localStorage.setItem(SESSIONS_KEY, JSON.stringify(settled));
    });
  }

  startNew(): void {
    this.activeId.set(null);
  }

  select(id: string): void {
    this.activeId.set(id);
  }

  ask(rawQuestion: string): void {
    const question = rawQuestion.trim();
    if (!question || this.isAsking()) {
      return;
    }

    const sessionId = this.activeId() ?? this.createSession(question);
    const turn: ChatTurn = {
      id: crypto.randomUUID(),
      question,
      askedAt: Date.now(),
      status: 'pending',
      results: [],
      message: null
    };
    this.updateSession(sessionId, (session) => ({ ...session, turns: [...session.turns, turn] }));

    this.api.ask(question).subscribe({
      next: (response) =>
        this.updateTurn(sessionId, turn.id, {
          status: 'done',
          results: response.results,
          message: response.message
        }),
      error: () =>
        this.updateTurn(sessionId, turn.id, { status: 'error', message: 'صار خطأ وما قدرنا نجيب النتائج. جرّب مرة ثانية.' })
    });
  }

  private createSession(question: string): string {
    const now = Date.now();
    const session: ChatSession = {
      id: crypto.randomUUID(),
      title: question.length > TITLE_LENGTH ? `${question.slice(0, TITLE_LENGTH)}…` : question,
      createdAt: now,
      updatedAt: now,
      turns: []
    };
    this.sessions.update((sessions) => [session, ...sessions]);
    this.activeId.set(session.id);
    return session.id;
  }

  private updateSession(id: string, change: (session: ChatSession) => ChatSession): void {
    this.sessions.update((sessions) =>
      sessions.map((session) =>
        session.id === id ? { ...change(session), updatedAt: Date.now() } : session
      )
    );
  }

  private updateTurn(sessionId: string, turnId: string, patch: Partial<ChatTurn>): void {
    this.updateSession(sessionId, (session) => ({
      ...session,
      turns: session.turns.map((turn) => (turn.id === turnId ? { ...turn, ...patch } : turn))
    }));
  }

  private load(): ChatSession[] {
    try {
      const stored = localStorage.getItem(SESSIONS_KEY);
      return stored ? (JSON.parse(stored) as ChatSession[]) : [];
    } catch {
      return [];
    }
  }
}
