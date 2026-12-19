import { ChangeDetectionStrategy, Component, ElementRef, input, output, afterRenderEffect, model, viewChild } from '@angular/core';

import { IconButton } from '../../ui/icon-button';

/** Question box: Enter sends, Shift+Enter adds a new line, grows with the text. */
@Component({
  selector: 'app-chat-composer',
  imports: [IconButton],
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
    .hint { margin: 0.5rem 0 0; text-align: center; font-size: 0.75rem; color: var(--text-muted); }
    kbd { font-family: inherit; padding: 0 0.3rem; border-radius: 0.3rem; border: 1px solid var(--border-strong); }
    @supports (field-sizing: content) {
      textarea { field-sizing: content; width: 0; }
    }
  `,
  template: `
    <form (submit)="send($event)">
      <label for="question" class="visually-hidden">سؤالك</label>
      <textarea
        #box
        id="question"
        rows="1" maxlength="4000"
        placeholder="اسأل عن أي موضوع برمجي…"
        [value]="text()"
        (input)="text.set(box.value)"
        (keydown.enter)="onEnter($any($event))"
      ></textarea>
      <app-icon-button icon="arrow" variant="primary" [submit]="true" [busy]="busy()"
        [disabled]="blocked() || !text().trim()" [label]="busy() ? 'بندوّر على الجواب' : 'اسأل'" />
    </form>
    <p class="hint"><kbd>Enter</kbd> للإرسال، <kbd>Shift</kbd> + <kbd>Enter</kbd> لسطر جديد</p>
  `
})
export class ChatComposer {
  readonly busy = input(false);
  readonly ask = output<string>();

  readonly text = model('');
  readonly blocked = input(false);
  private readonly box = viewChild.required<ElementRef<HTMLTextAreaElement>>('box');

  constructor() {
    if (!CSS.supports('field-sizing', 'content')) {
      afterRenderEffect(() => {
        this.text();
        const element = this.box().nativeElement;
        element.style.height = 'auto';
        element.style.height = element.scrollHeight + 'px';
      });
    }
  }

  protected onEnter(event: KeyboardEvent): void {
    if (!event.shiftKey && !event.isComposing) {
      this.send(event);
    }
  }

  protected send(event: Event): void {
    event.preventDefault();
    const question = this.text().trim();
    if (!question || this.busy() || this.blocked()) {
      return;
    }
    this.ask.emit(question);
  }

  focus(): void {
    this.box().nativeElement.focus();
  }

  /** Put a question in the box without sending it, so the user can edit it first. */
  fill(question: string): void {
    this.text.set(question);
    this.focus();
  }
}
