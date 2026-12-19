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
    .primary:hover:not(:disabled) { background: var(--accent); color: var(--on-accent); filter: brightness(1.08); }
    button:disabled { background: var(--surface-raised); color: var(--text-muted); cursor: not-allowed; }
    .spinner { width: 1.125rem; height: 1.125rem; border-radius: 50%; border: 2px solid currentColor; border-inline-end-color: transparent; animation: spin 800ms linear infinite; }
    @keyframes spin { to { transform: rotate(360deg); } }
  `,
  template: `
    <button
      [type]="submit() ? 'submit' : 'button'"
      [disabled]="disabled() || busy()"
      [class]="variant()"
      [attr.aria-label]="label()"
      [attr.title]="label()"
      [attr.aria-pressed]="pressed()"
      (click)="activate.emit()"
    >
      @if (busy()) { <span class="spinner" aria-hidden="true"></span> } @else { <app-icon [name]="icon()" /> }
    </button>
  `
})
export class IconButton {
  readonly disabled = input(false);
  readonly busy = input(false);
  readonly submit = input(false);
  readonly icon = input.required<IconName>();
  readonly label = input.required<string>();
  readonly variant = input<'quiet' | 'outline' | 'primary'>('quiet');
  /** Set for toggle buttons (true/false); leave null for plain actions. */
  readonly pressed = input<boolean | null>(null);
  readonly activate = output<void>();
}
