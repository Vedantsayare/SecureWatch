import { type ElementType, type ReactNode, forwardRef, useEffect } from "react";

interface Props {
  as?: ElementType;
  children: ReactNode;
  enabled?: boolean;
  allowPinchZoom?: boolean;
  shards?: unknown;
}

/**
 * Stand-in for the `react-remove-scroll` package that Radix dialogs use (see vite.config.ts).
 * It locks the page with a class from our own stylesheet instead of an injected <style>.
 */
export const RemoveScroll = forwardRef<HTMLElement, Props>(function RemoveScroll(
  { as: Element = "div", children, enabled = true, allowPinchZoom: _zoom, shards: _shards, ...rest },
  ref,
) {
  useEffect(() => {
    if (!enabled) return;
    const root = document.documentElement;
    root.classList.add("scroll-locked");
    return () => {
      root.classList.remove("scroll-locked");
    };
  }, [enabled]);
  return (
    <Element ref={ref} {...rest}>
      {children}
    </Element>
  );
});
