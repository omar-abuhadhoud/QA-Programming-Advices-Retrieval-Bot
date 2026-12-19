import { ChangeDetectionStrategy, Component, input, output } from '@angular/core';

import { Theme } from '../core/models';
import { IconButton } from '../ui/icon-button';

/** The slim column of actions that stays visible when the drawer is closed. */
@Component({
  selector: 'app-nav-rail',
  imports: [IconButton],
  changeDetection: ChangeDetectionStrategy.OnPush,
  styles: `
    :host {
      display: flex;
      flex-direction: column;
      align-items: center;
      gap: 10px;
      padding: 16px 10px;
      border-inline-end: 1px solid var(--border);
    }
    .spacer { flex: 1; }
  `,
  template: `
    <app-icon-button
      icon="menu"
      [label]="drawerOpen() ? 'إخفاء المحادثات' : 'إظهار المحادثات'"
      [pressed]="drawerOpen()"
      variant="outline"
      (activate)="toggleDrawer.emit()"
    />
    <app-icon-button icon="plus" label="محادثة جديدة" variant="primary" (activate)="newChat.emit()" />
    <span class="spacer"></span>
    <app-icon-button
      [icon]="theme() === 'dark' ? 'sun' : 'moon'"
      [label]="theme() === 'dark' ? 'التبديل للوضع الفاتح' : 'التبديل للوضع الداكن'"
      (activate)="toggleTheme.emit()"
    />
  `
})
export class NavRail {
  readonly drawerOpen = input.required<boolean>();
  readonly theme = input.required<Theme>();
  readonly toggleDrawer = output<void>();
  readonly newChat = output<void>();
  readonly toggleTheme = output<void>();
}
