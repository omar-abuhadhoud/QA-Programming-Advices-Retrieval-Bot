import {
  ChangeDetectionStrategy,
  Component,
  NgZone,
  ElementRef,
  afterRenderEffect,
  inject,
  viewChild
} from '@angular/core';

import { Retry } from '../../ui/retry';
import { ChatStore } from '../../core/chat-store.service';
import { ChatComposer } from './chat-composer';
import { TurnViewport } from './turn-viewport';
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
  imports: [ChatComposer, ChatTurnView, Retry, TurnViewport],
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
    .scroll { overflow-anchor: none; position: relative; flex: 1; min-height: 0; overflow-y: auto; display: flex; flex-direction: column; padding: 2.5rem var(--gutter) 1rem; }
    .column { width: 100%; max-width: var(--chat-content-width); margin-inline: auto; }
    .turns {
      display: flex;
      flex-direction: column;
      gap: 3rem;
      padding-block-end: 1rem;
    }
    .older, .status { min-height: 2.75rem; display: grid; place-items: center; }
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
      .turns { gap: 2.25rem; }
      .welcome h1 { font-size: 1.875rem; }
    }
  `,
  template: `
    <header class="header">
      <span class="dot" aria-hidden="true"></span>
      <h2>{{ store.activeSession()?.title || store.activeSession()?.turns?.[0]?.question || 'محادثة جديدة' }}</h2>
    </header>

    <div class="scroll" appTurnViewport #scroll>
      <div #column class="column" [class.welcome]="!store.activeSession()">
        @if (store.activeSession(); as session) {
          <div class="turns">
            @if (session.loading) {
              <p class="status" role="status">بنحمّل المحادثة…</p>
            } @else if (session.loadError) {
              <app-retry message="ما قدرنا نحمّل الرسائل." (retry)="loadHistory()" />
            } @else if (session.nextBefore !== null) {
              <button type="button" class="older" (click)="loadHistory()">اعرض الأسئلة الأقدم</button>
            }
            @for (turn of session.turns; track turn.id) {
              <app-chat-turn [turn]="turn" [virtual]="session.turns.length > 30" />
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
        <app-chat-composer [(text)]="store.text" [blocked]="store.blocked()" [busy]="store.isAsking()" (ask)="store.ask($event)" />
      </div>
    </div>
  `
})
export class ChatPage {
  protected readonly store = inject(ChatStore);
  protected readonly suggestions = SUGGESTIONS;
  private readonly scroll = viewChild.required<ElementRef<HTMLElement>>('scroll');
  protected readonly composer = viewChild.required(ChatComposer);

  private readonly zone = inject(NgZone);
  private readonly column = viewChild.required<ElementRef<HTMLElement>>('column');

  private anchor: HTMLElement | null = null;
  private anchorOffset = 0;

  protected loadHistory(): void {
    // Capture before replacing the button. Markdown can resize again after render.
    this.anchor = this.scroll().nativeElement.querySelector('app-chat-turn');
    this.anchorOffset = this.anchor?.offsetTop ?? 0;
    this.store.loadTurns();
  }

  constructor() {
    let following = true;
    let compensatedTop = -1;
    let previousId: number | null = null;
    let lastTurn: string | undefined;
    const preserveAnchor = (el: HTMLElement) => {
      if (!this.anchor?.isConnected) return;
      const offset = this.anchor.offsetTop;
      if (offset !== this.anchorOffset) {
        const before = el.scrollTop;
        el.scrollTop += offset - this.anchorOffset;
        compensatedTop = el.scrollTop;
        this.anchorOffset += compensatedTop - before;
      }
    };

    afterRenderEffect(onCleanup => {
      const el = this.scroll().nativeElement;
      const content = this.column().nativeElement;
      const onScroll = () => {
        following = el.scrollHeight - el.clientHeight - el.scrollTop < 48;
      };
      // Re-anchor once scrolling stops, so a later resize keeps the current row in view.
      const rememberVisibleTurn = () => {
        // A correction after prepending is not a new reading position.
        if (following || !lastTurn || el.scrollTop === compensatedTop) return;
        const rect = el.getBoundingClientRect();
        const row = document.elementFromPoint(rect.left + rect.width / 2, rect.top + 40)
          ?.closest<HTMLElement>('app-chat-turn');
        if (row && el.contains(row)) {
          this.anchor = row;
          this.anchorOffset = row.offsetTop;
        }
      };
      // Listen outside Angular so scrolling never schedules change detection.
      this.zone.runOutsideAngular(() => {
        el.addEventListener('scroll', onScroll, { passive: true });
        el.addEventListener('scrollend', rememberVisibleTurn);
        const observer = new ResizeObserver(() => {
          if (following && lastTurn) el.scrollTop = el.scrollHeight;
          else preserveAnchor(el);
        });
        observer.observe(content);
        observer.observe(el);
        onCleanup(() => {
          el.removeEventListener('scroll', onScroll);
          el.removeEventListener('scrollend', rememberVisibleTurn);
          observer.disconnect();
        });
      });
    });

    afterRenderEffect(() => {
      const session = this.store.activeSession();
      const el = this.scroll().nativeElement;
      const last = session?.turns.at(-1)?.id;
      const id = session?.id ?? null;
      const switched = id !== previousId && (!last || last !== lastTurn);
      if (switched || last !== lastTurn) {
        following = true;
        el.scrollTop = session ? el.scrollHeight : 0;
        this.anchor = null;
      } else if (!following) {
        preserveAnchor(el);
      }
      previousId = id;
      lastTurn = last;
    });
  }

  focusComposer(): void {
    this.composer().focus();
  }
}
