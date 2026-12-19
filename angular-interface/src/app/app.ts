import { ChangeDetectionStrategy, Component, inject, signal, viewChild } from '@angular/core';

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
    :host { display: flex; height: 100dvh; overflow: hidden; }
    app-chat-page { flex: 1; }
    @media (max-width: 860px) {
      app-session-drawer {
        position: fixed;
        inset-block: 0;
        inset-inline-start: 67px;
        z-index: 10;
        border-radius: 0 0 0 0;
        box-shadow: 0 0 0 100vmax rgb(0 0 0 / 0.35);
      }
    }
  `,
  template: `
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
        (choose)="openSession($event)"
        (openSettings)="openSettings()"
      />
    }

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

  protected openSession(id: string): void {
    this.store.select(id);
    this.closeDrawerOnSmallScreens();
  }

  protected openSettings(): void {
    // Intentionally empty: the settings page is planned but not built yet.
  }

  private closeDrawerOnSmallScreens(): void {
    if (!window.matchMedia('(min-width: 861px)').matches) {
      this.drawerOpen.set(false);
    }
  }
}
