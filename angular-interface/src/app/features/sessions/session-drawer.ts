import { ChangeDetectionStrategy, Component, computed, input, output, signal } from '@angular/core';

import { ChatSession } from '../../core/models';
import { Icon } from '../../ui/icon';
import { SessionItem } from './session-item';

interface SessionGroup {
  label: string;
  sessions: ChatSession[];
}

const DAY_MS = 24 * 60 * 60 * 1000;

@Component({
  selector: 'app-session-drawer',
  imports: [Icon, SessionItem],
  changeDetection: ChangeDetectionStrategy.OnPush,
  styles: `
    :host {
      display: flex;
      flex-direction: column;
      gap: 18px;
      flex: none;
      width: 280px;
      padding: 22px 14px 16px;
      background: var(--surface);
      border-inline-end: 1px solid var(--border);
    }
    h2 {
      margin: 0 8px;
      font-family: var(--font-display);
      font-size: 17px;
      font-weight: 700;
    }
    .search {
      display: flex;
      align-items: center;
      gap: 8px;
      height: 46px;
      padding: 0 16px;
      border-radius: var(--radius-pill);
      border: 1px solid var(--border-strong);
      background: var(--bg);
      color: var(--text-muted);
    }
    .search:focus-within { outline: 3px solid var(--focus); outline-offset: 2px; }
    .search input {
      flex: 1;
      min-width: 0;
      border: 0;
      background: transparent;
      outline: none;
      font-size: 14px;
      color: var(--text);
    }
    .search input::placeholder { color: var(--text-muted); }
    .list { flex: 1; overflow-y: auto; display: flex; flex-direction: column; gap: 4px; margin: 0 -4px; padding: 0 4px; }
    .group-label { margin: 10px 16px 4px; font-size: 13px; color: var(--text-muted); }
    .group-label:first-child { margin-top: 0; }
    .empty { margin: 8px 16px; font-size: 14px; color: var(--text-muted); }
    .settings {
      display: flex;
      align-items: center;
      justify-content: center;
      gap: 8px;
      height: 48px;
      border-radius: var(--radius-pill);
      border: 1px solid var(--border-strong);
      background: transparent;
      color: var(--text);
      font-size: 15px;
      font-weight: 500;
      transition: background-color 150ms ease;
    }
    .settings:hover { background: var(--surface-raised); }
    .settings app-icon { color: var(--accent-text); }
  `,
  template: `
    <h2 id="sessions-title">المحادثات</h2>

    <label class="search">
      <app-icon name="search" />
      <span class="visually-hidden">ابحث بالمحادثات</span>
      <input type="search" placeholder="ابحث بالمحادثات" [value]="query()" (input)="query.set($any($event.target).value)" />
    </label>

    <nav class="list" aria-labelledby="sessions-title">
      @for (group of groups(); track group.label) {
        <p class="group-label">{{ group.label }}</p>
        @for (session of group.sessions; track session.id) {
          <app-session-item [title]="session.title" [active]="session.id === activeId()" (choose)="choose.emit(session.id)" />
        }
      } @empty {
        <p class="empty">{{ query() ? 'ما في محادثات بتطابق بحثك.' : 'لسا ما سألت أي سؤال. محادثاتك بتظهر هون.' }}</p>
      }
    </nav>

    <!-- Placeholder: the settings page is not built yet, so this button does nothing on purpose. -->
    <button type="button" class="settings" (click)="openSettings.emit()">
      <app-icon name="settings" />
      الإعدادات
    </button>
  `
})
export class SessionDrawer {
  readonly sessions = input.required<ChatSession[]>();
  readonly activeId = input<string | null>(null);
  readonly choose = output<string>();
  readonly openSettings = output<void>();

  protected readonly query = signal('');

  protected readonly groups = computed<SessionGroup[]>(() => {
    const query = this.query().trim().toLowerCase();
    const matching = this.sessions().filter((session) => !query || session.title.toLowerCase().includes(query));

    const startOfToday = new Date().setHours(0, 0, 0, 0);
    const buckets: SessionGroup[] = [
      { label: 'اليوم', sessions: [] },
      { label: 'آخر ٧ أيام', sessions: [] },
      { label: 'أقدم', sessions: [] }
    ];
    for (const session of [...matching].sort((a, b) => b.updatedAt - a.updatedAt)) {
      const index = session.updatedAt >= startOfToday ? 0 : session.updatedAt >= startOfToday - 6 * DAY_MS ? 1 : 2;
      buckets[index].sessions.push(session);
    }
    return buckets.filter((bucket) => bucket.sessions.length > 0);
  });
}
