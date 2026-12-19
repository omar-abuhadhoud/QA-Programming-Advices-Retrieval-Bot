import {
  ChangeDetectionStrategy,
  Component,
  ElementRef,
  afterRenderEffect,
  inject,
  viewChild
} from '@angular/core';

import { ChatStore } from '../../core/chat-store.service';
import { ChatComposer } from './chat-composer';
import { ChatTurnView } from './chat-turn';

/** Real questions from the live sessions; choosing one fills the box, it does not send it. */
const SUGGESTIONS = [
  'كيف أتعلم البرمجة لحالي من غير ما أضيع؟',
  'هل استخدام الذكاء الاصطناعي بخرب تعلمي للبرمجة؟',
  'كم ساعة لازم أدرس باليوم؟',
  'حاسس إني نسيت كل اللي تعلمته، لازم أعيد من الأول؟'
];

@Component({
  selector: 'app-chat-page',
  imports: [ChatComposer, ChatTurnView],
  changeDetection: ChangeDetectionStrategy.OnPush,
  styles: `
    /* Side margins are a share of the chat area, so the text column breathes on wide screens. */
    :host { --gutter: clamp(1rem, 6%, 5rem); position: relative; display: flex; flex-direction: column; min-width: 0; min-height: 0; height: 100%; }
    /* Header names the conversation, so the panel reads as one framed object. */
    .header {
      flex: none;
      display: flex;
      align-items: center;
      gap: 0.625rem;
      min-height: 3.5rem;
      padding: 0 var(--gutter);
      border-bottom: 1px solid var(--border);
    }
    .header .dot { flex: none; width: 0.5rem; height: 0.5rem; border-radius: var(--radius-pill); background: var(--accent); }
    .header h2 {
      margin: 0;
      min-width: 0;
      font-family: var(--font-display);
      font-size: 0.9375rem;
      font-weight: 600;
      white-space: nowrap;
      overflow: hidden;
      text-overflow: ellipsis;
    }
    .scroll { position: relative; flex: 1; min-height: 0; overflow-y: auto; display: flex; flex-direction: column; padding: 2.5rem var(--gutter) 1rem; }
    .column { width: 100%; max-width: 48rem; margin-inline: auto; }
    /* One container holds the whole conversation of a session. */
    .turns {
      display: flex;
      flex-direction: column;
      gap: 2rem;
      padding: clamp(1rem, 3%, 1.75rem);
      border-radius: var(--radius-lg);
      border: 1px solid var(--border);
      background: var(--surface);
    }
    .older {
      align-self: center;
      padding: 0.5rem 1rem;
      border-radius: var(--radius-pill);
      border: 1px solid var(--border-strong);
      background: transparent;
      color: var(--text-muted);
      font-size: 0.8125rem;
    }
    .older:hover { color: var(--text); background: var(--surface-raised); }
    .status { margin: 0; color: var(--text-muted); text-align: center; font-size: 0.875rem; }

    .welcome { flex: 1; display: flex; flex-direction: column; justify-content: center; gap: 1rem; padding-bottom: 6vh; }
    .welcome h1 {
      margin: 0;
      font-family: var(--font-display);
      font-size: 2.5rem;
      font-weight: 600;
      line-height: 1.35;
      letter-spacing: -0.01em;
    }
    .welcome p { margin: 0; max-width: 34rem; color: var(--text-muted); font-size: 1.0625rem; line-height: 1.8; }
    .suggestions { list-style: none; margin: 1.25rem 0 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 16rem), 1fr)); gap: 0.625rem; }
    .suggestions button {
      width: 100%;
      height: 100%;
      padding: 0.875rem 1rem;
      border-radius: var(--radius-md);
      border: 1px solid var(--border);
      background: var(--surface);
      color: var(--text);
      font-size: 0.9375rem;
      line-height: 1.6;
      text-align: start;
      transition: border-color 150ms ease, background-color 150ms ease;
    }
    .suggestions button:hover { border-color: var(--accent); background: var(--surface-raised); }

    .composer { position: relative; flex: none; padding: 0.75rem var(--gutter) 1rem; border-top: 1px solid var(--border); background: var(--surface); }
    @media (max-width: 640px) {
      .scroll { padding-top: 1rem; }
      .turns { padding: 0.75rem; gap: 1.5rem; }
      .welcome h1 { font-size: 1.875rem; }
    }
  `,
  template: `
    <header class="header">
      <span class="dot" aria-hidden="true"></span>
      <h2>{{ store.activeSession()?.title || store.activeSession()?.turns?.[0]?.question || 'محادثة جديدة' }}</h2>
    </header>

    <div class="scroll" #scroll>
      <div class="column" [class.welcome]="!store.activeSession()">
        @if (store.activeSession(); as session) {
          <div class="turns">
            @if (store.loadingTurns()) {
              <p class="status" role="status">بنحمّل المحادثة…</p>
            } @else if (session.nextBefore !== null) {
              <button type="button" class="older" (click)="store.loadOlder()">اعرض الأسئلة الأقدم</button>
            }
            @for (turn of session.turns; track turn.id) {
              <app-chat-turn [turn]="turn" />
            }
          </div>
        } @else {
          <h1>شو سؤالك البرمجي؟</h1>
          <p>اسأل بكلماتك، والجواب بيجيك من جلسات الأسئلة والأجوبة، مع رابط للحظة اللي انحكى فيها بالفيديو.</p>
          <ul class="suggestions" aria-label="أسئلة مقترحة">
            @for (suggestion of suggestions; track suggestion) {
              <li><button type="button" (click)="composer().fill(suggestion)">{{ suggestion }}</button></li>
            }
          </ul>
        }
      </div>
    </div>

    <div class="composer">
      <div class="column">
        <app-chat-composer [busy]="store.isAsking()" (ask)="store.ask($event)" />
      </div>
    </div>
  `
})
export class ChatPage {
  protected readonly store = inject(ChatStore);
  protected readonly suggestions = SUGGESTIONS;
  private readonly scroll = viewChild.required<ElementRef<HTMLElement>>('scroll');
  protected readonly composer = viewChild.required(ChatComposer);

  constructor() {
    // Keep the newest turn in view whenever the conversation changes.
    afterRenderEffect(() => {
      this.store.activeSession();
      const element = this.scroll().nativeElement;
      element.scrollTop = element.scrollHeight;
    });
  }

  focusComposer(): void {
    this.composer().focus();
  }
}
