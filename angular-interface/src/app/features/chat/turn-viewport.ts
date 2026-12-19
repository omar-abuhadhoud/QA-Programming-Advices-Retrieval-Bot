import { Directive, ElementRef, NgZone, inject } from '@angular/core';

/** One observer for the conversation, with extra room to render before a row enters view. */
@Directive({ selector: '[appTurnViewport]' })
export class TurnViewport {
  private readonly callbacks = new Map<Element, (height: number | null) => void>();
  private readonly root = inject(ElementRef<HTMLElement>).nativeElement;
  private readonly observer = inject(NgZone).runOutsideAngular(() =>
    new IntersectionObserver(entries => {
      for (const entry of entries) {
        const show = entry.isIntersecting || entry.target.matches(':focus-within');
        this.callbacks.get(entry.target)?.(show ? null : entry.boundingClientRect.height);
      }
    }, { root: this.root, rootMargin: '1200px 0px' })
  );

  watch(element: HTMLElement, setHeight: (height: number | null) => void): () => void {
    this.callbacks.set(element, setHeight);
    this.observer.observe(element);
    return () => {
      this.observer.unobserve(element);
      this.callbacks.delete(element);
    };
  }

  ngOnDestroy(): void {
    this.observer.disconnect();
    this.callbacks.clear();
  }
}
