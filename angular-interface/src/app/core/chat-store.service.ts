import { Injectable, computed, inject, signal } from '@angular/core';
import { Subscription, timer } from 'rxjs';

import { ChatApi } from './chat-api.service';
import { ApiSession, ApiTurn, ChatSession, ChatTurn, SessionSummary } from './models';

const PAGE = 50;
const CACHE_SIZE = 6;
const MAX_CACHED_TURNS = 60;
const CURRENT = 'qa-chat.current';

@Injectable({ providedIn: 'root' })
export class ChatStore {
  private readonly api = inject(ChatApi);
  private readonly cache = new Map<number, ChatSession>();
  private readonly drafts = new Map<number, string>();
  private listRequest?: Subscription;
  private searchDelay?: Subscription;
  private restoreRequest?: Subscription;
  private offset = 0;
  private nextDraft = -1;

  readonly text = signal('');
  readonly query = signal('');
  readonly sessions = signal<SessionSummary[]>([]);
  readonly sessionsError = signal(false);
  readonly listing = signal(false);
  readonly more = signal(false);
  readonly activeSession = signal<ChatSession | null>(null);
  readonly activeId = computed(() => this.activeSession()?.id ?? null);
  readonly isAsking = computed(() => this.activeSession()?.turns.at(-1)?.status === 'pending');
  readonly blocked = computed(() => this.isAsking() || this.activeSession()?.loaded === false);

  constructor() {
    this.loadSessions();
    const id = Number(sessionStorage.getItem(CURRENT));
    if (id > 0) {
      this.restoreRequest = this.api.session(id).subscribe({
        next: session => {
          if (!this.text()) this.select(summaryOf(session));
        },
        error: error => {
          if (error.status === 404) sessionStorage.removeItem(CURRENT);
        }
      });
    }
  }

  search(value: string): void {
    if (value === this.query()) return;
    this.query.set(value);
    this.listRequest?.unsubscribe();
    this.searchDelay?.unsubscribe();
    this.sessions.set([]);
    this.offset = 0;
    this.more.set(false);
    this.sessionsError.set(false);
    this.listing.set(true);
    this.searchDelay = timer(value ? 220 : 0).subscribe(() => this.loadSessions());
  }

  loadSessions(): void {
    this.listRequest?.unsubscribe();
    this.sessionsError.set(false);
    this.listing.set(true);
    this.listRequest = this.api.sessions(this.offset, this.query().trim(), PAGE + 1).subscribe({
      next: page => {
        const rows = page.slice(0, PAGE);
        const merged = new Map(this.sessions().map(item => [item.id, item]));
        for (const row of rows) {
          if (!merged.has(row.id)) merged.set(row.id, summaryOf(row));
        }
        this.sessions.set([...merged.values()]);
        this.offset += rows.length;
        this.more.set(page.length > PAGE);
        this.listing.set(false);
      },
      error: () => {
        this.listing.set(false);
        this.sessionsError.set(true);
      }
    });
  }

  startNew(): void {
    this.activate(null);
  }

  select(item: SessionSummary): void {
    const session = this.cache.get(item.id) ?? { ...item, turns: [], loaded: false, nextBefore: null, loading: false, loadError: false };
    this.activate(session);
    if (!session.loaded) this.loadTurns();
  }

  private activate(session: ChatSession | null): void {
    this.restoreRequest?.unsubscribe();
    if (session && session.id === this.activeId()) return;
    const previous = this.activeId() ?? 0;
    if (previous < 0 && !this.isAsking()) {
      this.cache.delete(previous);
      if (this.text()) this.drafts.set(0, this.text());
    }
    if (this.text() && (previous >= 0 || this.isAsking())) this.drafts.set(previous, this.text());
    else this.drafts.delete(previous);
    this.text.set(this.drafts.get(session?.id ?? 0) ?? '');
    this.activeSession.set(session);
    if (session) this.save(session);
    if (session && session.id > 0) sessionStorage.setItem(CURRENT, String(session.id));
    else sessionStorage.removeItem(CURRENT);
    if (!session) this.trimCache();
  }

  private save(session: ChatSession): void {
    this.cache.delete(session.id);
    this.cache.set(session.id, session);
    if (this.activeId() === session.id) this.activeSession.set(session);
    this.trimCache();
  }

  private trimCache(): void {
    for (const [id, session] of this.cache) {
      // Release unusually large histories as soon as they leave the screen.
      if (this.cache.size <= CACHE_SIZE && session.turns.length <= MAX_CACHED_TURNS) continue;
      if (id !== this.activeId() && !session.loading && session.turns.at(-1)?.status !== 'pending') {
        this.cache.delete(id);
      }
    }
  }

  loadTurns(): void {
    const session = this.activeSession();
    if (!session || session.loading || (session.loaded && session.nextBefore === null)) return;
    this.save({ ...session, loading: true, loadError: false });
    this.api.turns(session.id, session.nextBefore).subscribe({
      next: page => {
        const current = this.cache.get(session.id)!;
        const known = new Set(current.turns.map(turn => turn.id));
        const older = page.turns.map(toTurn).filter(turn => {
          if (known.has(turn.id)) return false;
          known.add(turn.id);
          return true;
        });
        this.save({
          ...current, loaded: true, loading: false, nextBefore: page.next_before,
          turns: [...older, ...current.turns]
        });
      },
      error: () => this.save({ ...this.cache.get(session.id)!, loading: false, loadError: true })
    });
  }

  ask(rawQuestion: string): void {
    const question = rawQuestion.trim();
    if (!question || this.blocked()) return;
    this.restoreRequest?.unsubscribe();
    const session = this.activeSession() ?? {
      id: this.nextDraft--, updatedAt: Date.now(), title: question, loaded: true,
      nextBefore: null, turns: [], loading: false, loadError: false
    };
    const id = session.id;
    const turn: ChatTurn = {
      id: crypto.randomUUID(), question, status: 'pending', answer: null, sources: [], message: null
    };
    this.text.set('');
    this.drafts.delete(this.activeId() ?? 0);
    const pending = { ...session, turns: [...session.turns.filter(t => t.status !== 'error'), turn] };
    this.activeSession.set(pending);
    this.save(pending);

    this.api.send(question, id < 0 ? null : id).subscribe({
      next: response => {
        const current = this.cache.get(id)!;
        const done: ChatTurn = { ...turn, status: 'done', answer: response.answer, sources: response.sources };
        const saved = {
          ...current, id: response.session_id, updatedAt: Date.now(),
          turns: current.turns.map(item => item.id === turn.id ? done : item)
        };
        if (id < 0) {
          this.cache.delete(id);
          if (this.activeId() === id) {
            this.activeSession.set(saved);
            sessionStorage.setItem(CURRENT, String(saved.id));
          }
          const draft = this.drafts.get(id);
          if (draft) this.drafts.set(saved.id, draft);
          this.drafts.delete(id);
        }
        this.save(saved);
        // Keep the index independent of the bounded message cache.
        const summary = { id: saved.id, updatedAt: saved.updatedAt, title: saved.title };
        if (summary.title.toLowerCase().includes(this.query().trim().toLowerCase())) {
          this.sessions.update(items => [summary, ...items.filter(item => item.id !== saved.id)]);
        }
      },
      error: () => {
        const current = this.cache.get(id)!;
        const failed: ChatTurn = { ...turn, status: 'error', message: 'صار خطأ وما قدرنا نجيب الجواب. جرّب مرة ثانية.' };
        if (id < 0 && this.activeId() !== id) {
          this.cache.delete(id);
          this.drafts.delete(id);
          if (!this.drafts.has(0)) this.drafts.set(0, question);
          return;
        }
        this.save({ ...current, turns: current.turns.map(item => item.id === turn.id ? failed : item) });
      }
    });
  }
}

function summaryOf(session: ApiSession): SessionSummary {
  return { id: session.id, updatedAt: Date.parse(session.last_active_at), title: session.title ?? 'محادثة بدون عنوان' };
}

function toTurn(turn: ApiTurn): ChatTurn {
  return {
    id: String(turn.id), question: turn.question, status: 'done',
    answer: turn.answer, sources: turn.sources ?? [], message: null
  };
}
