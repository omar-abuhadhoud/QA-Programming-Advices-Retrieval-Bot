import { ChangeDetectionStrategy, Component, computed, input, output } from '@angular/core';

import { SessionSummary } from '../../core/models';
import { Retry } from '../../ui/retry';
import { Icon } from '../../ui/icon';
import { SessionItem } from './session-item';

interface SessionGroup {
  label: string;
  sessions: SessionSummary[];
}

const DAY_MS = 24 * 60 * 60 * 1000;

@Component({
  selector: 'app-session-drawer',
  imports: [Icon, SessionItem, Retry],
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
    .more { border: 0; background: transparent; color: var(--accent-text); padding: .5rem; }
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
      <input type="search" maxlength="200" placeholder="ابحث بالمحادثات" [value]="query()" (input)="search.emit($any($event.target).value)" />
    </label>

    <nav class="list" aria-labelledby="sessions-title">
      @for (group of groups(); track group.label) {
        <p class="group-label">{{ group.label }}</p>
        @for (session of group.sessions; track session.id) {
          <app-session-item [title]="session.title" [active]="session.id === activeId()" (choose)="choose.emit(session)" />
        }
      }
      @if (listing()) {
        <p class="empty" role="status">بنحمّل المحادثات…</p>
      } @else if (loadError()) {
        <app-retry message="ما قدرنا نجيب محادثاتك." (retry)="retry.emit()" />
      } @else if (more()) {
        <button class="more" type="button" (click)="retry.emit()">عرض المزيد</button>
      } @else if (!sessions().length) {
        <p class="empty">{{ query() ? 'ما في محادثات بتطابق بحثك.' : 'لسا ما سألت أي سؤال. محادثاتك بتظهر هون.' }}</p>
      }
    </nav>

    <!-- Placeholder: the settings page is not built yet, so this button does nothing on purpose. -->
    <button type="button" class="settings" disabled title="قريبًا">
      <app-icon name="settings" />
      الإعدادات
    </button>
  `
})
export class SessionDrawer {
  readonly sessions = input.required<SessionSummary[]>();
  readonly activeId = input<number | null>(null);
  readonly loadError = input(false);
  readonly choose = output<SessionSummary>();
  readonly retry = output<void>();
  readonly listing = input(false);
  readonly more = input(false);
  readonly search = output<string>();

  readonly query = input('');

  protected readonly groups = computed<SessionGroup[]>(() => {
    const startOfToday = new Date().setHours(0, 0, 0, 0);
    const buckets: SessionGroup[] = [
      { label: 'اليوم', sessions: [] },
      { label: 'آخر ٧ أيام', sessions: [] },
      { label: 'أقدم', sessions: [] }
    ];
    for (const session of this.sessions()) {
      const index = session.updatedAt >= startOfToday ? 0 : session.updatedAt >= startOfToday - 6 * DAY_MS ? 1 : 2;
      buckets[index].sessions.push(session);
    }
    return buckets.filter((bucket) => bucket.sessions.length > 0);
  });
}
