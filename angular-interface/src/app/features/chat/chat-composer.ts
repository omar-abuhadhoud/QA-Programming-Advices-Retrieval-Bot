import { ChangeDetectionStrategy, Component, ElementRef, input, output, signal, viewChild } from '@angular/core';

const MAX_HEIGHT = 180;

/** Question box: Enter sends, Shift+Enter adds a new line, grows with the text. */
@Component({
  selector: 'app-chat-composer',
  changeDetection: ChangeDetectionStrategy.OnPush,
  styles: `
    :host { display: block; }
    form {
      display: flex;
      align-items: flex-end;
      gap: 10px;
      padding: 8px;
      border-radius: var(--radius-lg);
      border: 1px solid var(--border-strong);
      background: var(--surface);
    }
    form:focus-within { border-color: var(--accent); }
    textarea {
      flex: 1;
      min-width: 0;
      border: 0;
      resize: none;
      background: transparent;
      outline: none;
      padding: 10px 14px;
      font-size: 16px;
      line-height: 1.6;
      max-height: 180px; /* keep in sync with MAX_HEIGHT */
    }
    textarea::placeholder { color: var(--text-muted); }
    button {
      flex: none;
      height: 48px;
      padding: 0 24px;
      border: 0;
      border-radius: var(--radius-pill);
      background: var(--accent);
      color: var(--on-accent);
      font-size: 15px;
      font-weight: 600;
    }
    button:disabled { opacity: 0.5; cursor: not-allowed; }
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
      <button type="submit" [disabled]="busy() || !text().trim()">{{ busy() ? 'بندوّر…' : 'اسأل' }}</button>
    </form>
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

  private resize(): void {
    const element = this.box().nativeElement;
    element.style.height = 'auto';
    element.style.height = `${Math.min(element.scrollHeight, MAX_HEIGHT)}px`;
  }
}
