import { ChangeDetectionStrategy, Component, inject, signal, viewChild } from '@angular/core';

import { SessionSummary } from './core/models';
import { ChatStore } from './core/chat-store.service';
import { ThemeService } from './core/theme.service';
import { ChatPage } from './features/chat/chat-page';
import { SessionDrawer } from './features/sessions/session-drawer';
import { NavRail } from './layout/nav-rail';

@Component({
  selector: 'app-root',
  imports: [NavRail, SessionDrawer, ChatPage],
  changeDetection: ChangeDetectionStrategy.OnPush,
  styles: `
    /* App frame: a quiet canvas holding two separate panels with a gap between them. */
    :host {
      position: relative;
      display: flex;
      gap: var(--frame-gap);
      height: 100%;
      padding: var(--frame-gap);
      overflow: hidden;
      background: var(--canvas);
    }
    .sidebar {
      position: relative;
      display: flex;
      flex: none;
      height: 100%;
      min-height: 0;
      border-radius: var(--radius-lg);
      border: 1px solid var(--border);
      background: var(--panel);
      color: var(--text);
    }
    app-nav-rail { flex: 0 0 var(--rail-width); height: 100%; }
    /* A share of the window, within readable limits; min-width: 0 lets long titles truncate. */
    app-session-drawer { width: clamp(13rem, 18vw, 19rem); min-width: 0; height: 100%; border-inline-start: 1px solid var(--border); }
    app-chat-page {
      position: relative;
      flex: 1;
      min-width: 0;
      height: 100%;
      border-radius: var(--radius-lg);
      background: var(--panel);
      border: 1px solid var(--border);
      overflow: hidden;
    }
    @media (max-width: 860px) {
      /* Small screens: panels go edge to edge, and the session list slides over the chat. */
      :host { padding: 0; gap: 0; }
      .sidebar { border-radius: 0; border: 0; border-inline-end: 1px solid var(--border); position: static; }
      app-chat-page { border-radius: 0; border: 0; }
      app-session-drawer {
        position: absolute;
        inset-block: 0;
        inset-inline-start: var(--rail-width);
        z-index: 10;
        width: min(20rem, calc(100% - var(--rail-width)));
        background: var(--panel);
        box-shadow: 0 0 0 100vmax rgb(5 7 18 / 0.55);
      }
    }
  `,
  template: `
    <div class="sidebar">
      <app-nav-rail
        [drawerOpen]="drawerOpen()"
        [theme]="theme.theme()"
        (toggleDrawer)="drawerOpen.set(!drawerOpen())"
        (newChat)="newChat()"
        (toggleTheme)="theme.toggle()"
      />

      @if (drawerOpen()) {
        <app-session-drawer
          [sessions]="store.sessions()"
          [activeId]="store.activeId()"
          [loadError]="store.sessionsError()"
          (choose)="openSession($event)"
          (retry)="store.loadSessions()"
          [listing]="store.listing()"
          [more]="store.more()"
          [query]="store.query()"
          (search)="store.search($event)"
        />
      }
    </div>

    <app-chat-page />
  `
})
export class App {
  protected readonly store = inject(ChatStore);
  protected readonly theme = inject(ThemeService);
  protected readonly drawerOpen = signal(window.matchMedia('(min-width: 861px)').matches);
  private readonly chatPage = viewChild.required(ChatPage);

  protected newChat(): void {
    this.store.startNew();
    this.closeDrawerOnSmallScreens();
    this.chatPage().focusComposer();
  }

  protected openSession(session: SessionSummary): void {
    this.store.select(session);
    this.closeDrawerOnSmallScreens();
  }

  private closeDrawerOnSmallScreens(): void {
    if (!window.matchMedia('(min-width: 861px)').matches) {
      this.drawerOpen.set(false);
    }
  }
}
