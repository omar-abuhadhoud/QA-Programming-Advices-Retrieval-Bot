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
      gap: 1rem;
      width: 100%;
      min-height: 0;
      padding: 1.375rem 0.75rem 1rem;
    }
    h2 {
      margin: 0 0.75rem;
      font-family: var(--font-display);
      font-size: 1.125rem;
      font-weight: 600;
    }
    .search {
      display: flex;
      align-items: center;
      gap: 0.5rem;
      height: 2.75rem;
      padding: 0 0.875rem;
      border-radius: var(--radius-md);
      background: var(--surface);
      border: 1px solid var(--border);
      color: var(--text-muted);
      transition: border-color 150ms ease;
    }
    .search:focus-within { border-color: var(--accent); outline: 3px solid var(--accent-soft); outline-offset: 0; }
    .search input {
      flex: 1;
      min-width: 0;
      border: 0;
      background: transparent;
      outline: none;
      font-size: 0.875rem;
      color: var(--text);
    }
    .search input::placeholder { color: var(--text-muted); }
    .list { flex: 1; min-height: 0; overflow-y: auto; display: flex; flex-direction: column; gap: 0.125rem; margin: 0 -0.25rem; padding: 0 0.25rem; }
    .group-label { margin: 0.875rem 0.75rem 0.375rem; font-size: 0.75rem; font-weight: 500; color: var(--text-muted); }
    .group-label:first-child { margin-top: 0; }
    .empty { margin: 0.5rem 0.75rem; font-size: 0.875rem; line-height: 1.7; color: var(--text-muted); }
    .retry { border: 0; padding: 0; background: none; color: var(--accent-text); text-decoration: underline; font-size: inherit; }
    .settings {
      display: flex;
      align-items: center;
      gap: 0.625rem;
      height: 2.75rem;
      padding: 0 0.75rem;
      border: 0;
      border-radius: var(--radius-md);
      background: transparent;
      color: var(--text-muted);
      font-size: 0.875rem;
      transition: background-color 150ms ease, color 150ms ease;
    }
    .settings:hover { background: var(--surface-raised); color: var(--text); }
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
        @if (loadError()) {
          <p class="empty" role="alert">ما قدرنا نجيب محادثاتك. <button type="button" class="retry" (click)="retry.emit()">جرّب مرة ثانية</button></p>
        } @else {
        <p class="empty">{{ query() ? 'ما في محادثات بتطابق بحثك.' : 'لسا ما سألت أي سؤال. محادثاتك بتظهر هون.' }}</p>
        }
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
  readonly activeId = input<number | null>(null);
  readonly loadError = input(false);
  readonly choose = output<number>();
  readonly retry = output<void>();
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
