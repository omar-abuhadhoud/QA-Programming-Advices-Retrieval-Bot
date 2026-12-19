import { ChangeDetectionStrategy, Component, ElementRef, input, output, signal, viewChild } from '@angular/core';

import { Icon } from '../../ui/icon';

/** Question box: Enter sends, Shift+Enter adds a new line, grows with the text. */
@Component({
  selector: 'app-chat-composer',
  imports: [Icon],
  changeDetection: ChangeDetectionStrategy.OnPush,
  styles: `
    :host { position: relative; display: block; width: 100%; }
    form {
      display: flex;
      align-items: flex-end;
      gap: 0.5rem;
      padding: 0.5rem;
      border-radius: var(--radius-lg);
      border: 1px solid var(--border-strong);
      background: var(--surface);
      box-shadow: var(--shadow);
      transition: border-color 150ms ease, box-shadow 150ms ease;
    }
    form:focus-within { border-color: var(--accent); box-shadow: var(--shadow), 0 0 0 4px var(--accent-soft); }
    textarea {
      flex: 1;
      min-width: 0;
      border: 0;
      resize: none;
      background: transparent;
      outline: none;
      padding: 0.625rem 0.75rem;
      font-size: 1rem;
      line-height: 1.6;
      max-height: 11.25rem;
    }
    textarea::placeholder { color: var(--text-muted); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
    button {
      flex: none;
      width: 2.75rem;
      height: 2.75rem;
      display: inline-flex;
      align-items: center;
      justify-content: center;
      border: 0;
      border-radius: var(--radius-md);
      background: var(--accent);
      color: var(--on-accent);
      transition: filter 150ms ease, opacity 150ms ease;
    }
    button:hover:not(:disabled) { filter: brightness(1.08); }
    button:disabled { background: var(--surface-raised); color: var(--text-muted); cursor: not-allowed; }
    .spinner {
      width: 1.125rem;
      height: 1.125rem;
      border-radius: 50%;
      border: 2px solid currentColor;
      border-inline-end-color: transparent;
      animation: spin 800ms linear infinite;
    }
    @keyframes spin { to { transform: rotate(360deg); } }
    .hint { margin: 0.5rem 0 0; text-align: center; font-size: 0.75rem; color: var(--text-muted); }
    kbd { font-family: inherit; padding: 0 0.3rem; border-radius: 0.3rem; border: 1px solid var(--border-strong); }
  `,
  template: `
    <form (submit)="send($event)">
      <label for="question" class="visually-hidden">سؤالك</label>
      <textarea
        #box
        id="question"
        rows="1"
        placeholder="اسأل عن أي موضوع برمجي…"
        [value]="text()"
        (input)="onInput(box)"
        (keydown.enter)="onEnter($any($event))"
      ></textarea>
      <button type="submit" [disabled]="busy() || !text().trim()" [attr.aria-label]="busy() ? 'بندوّر على الجواب' : 'اسأل'" [attr.title]="busy() ? 'بندوّر على الجواب' : 'اسأل'">
        @if (busy()) {
          <span class="spinner" aria-hidden="true"></span>
        } @else {
          <app-icon name="arrow" />
        }
      </button>
    </form>
    <p class="hint"><kbd>Enter</kbd> للإرسال، <kbd>Shift</kbd> + <kbd>Enter</kbd> لسطر جديد</p>
  `
})
export class ChatComposer {
  readonly busy = input(false);
  readonly ask = output<string>();

  protected readonly text = signal('');
  private readonly box = viewChild.required<ElementRef<HTMLTextAreaElement>>('box');

  protected onInput(box: HTMLTextAreaElement): void {
    this.text.set(box.value);
    this.resize();
  }

  protected onEnter(event: KeyboardEvent): void {
    if (!event.shiftKey && !event.isComposing) {
      this.send(event);
    }
  }

  protected send(event: Event): void {
    event.preventDefault();
    const question = this.text().trim();
    if (!question || this.busy()) {
      return;
    }
    this.ask.emit(question);
    this.text.set('');
    this.box().nativeElement.value = '';
    this.resize();
  }

  focus(): void {
    this.box().nativeElement.focus();
  }

  /** Put a question in the box without sending it, so the user can edit it first. */
  fill(question: string): void {
    this.text.set(question);
    this.box().nativeElement.value = question;
    this.resize();
    this.focus();
  }

  private resize(): void {
    const element = this.box().nativeElement;
    element.style.height = 'auto';
    // max-height is in rem, so read it from CSS: it scales with the window.
    const maxHeight = parseFloat(getComputedStyle(element).maxHeight);
    element.style.height = `${Math.min(element.scrollHeight, maxHeight)}px`;
  }
}
