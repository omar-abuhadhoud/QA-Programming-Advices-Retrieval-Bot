import { ChangeDetectionStrategy, Component, input, output } from '@angular/core';

import { Icon, IconName } from './icon';

/**
 * Round icon-only button. `label` is required because it is the button's
 * only accessible name. Variants: quiet (default), outline, primary.
 */
@Component({
  selector: 'app-icon-button',
  imports: [Icon],
  changeDetection: ChangeDetectionStrategy.OnPush,
  styles: `
    :host { display: inline-flex; }
    button {
      width: 2.75rem;
      height: 2.75rem;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      border-radius: var(--radius-md);
      border: 1px solid transparent;
      background: transparent;
      color: var(--text-muted);
      transition: background-color 150ms ease, color 150ms ease;
    }
    button:hover { background: var(--surface-raised); color: var(--text); }
    button[aria-pressed='true'] { background: var(--surface-raised); color: var(--text); }
    .outline { border-color: var(--border-strong); }
    .primary { background: var(--accent); color: var(--on-accent); }
    .primary:hover { background: var(--accent); color: var(--on-accent); filter: brightness(1.08); }
  `,
  template: `
    <button
      type="button"
      [class]="variant()"
      [attr.aria-label]="label()"
      [attr.title]="label()"
      [attr.aria-pressed]="pressed()"
      (click)="activate.emit()"
    >
      <app-icon [name]="icon()" />
    </button>
  `
})
export class IconButton {
  readonly icon = input.required<IconName>();
  readonly label = input.required<string>();
  readonly variant = input<'quiet' | 'outline' | 'primary'>('quiet');
  /** Set for toggle buttons (true/false); leave null for plain actions. */
  readonly pressed = input<boolean | null>(null);
  readonly activate = output<void>();
}
