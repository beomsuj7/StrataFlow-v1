/**
 * Ambient module declarations for packages without installed type definitions.
 * TODO: Install these packages when needed at runtime.
 */

declare module 'react-markdown' {
  import type { FC, ReactNode } from 'react';
  interface ReactMarkdownProps {
    children: string;
    className?: string;
    components?: Record<string, FC<any>>;
  }
  const ReactMarkdown: FC<ReactMarkdownProps>;
  export default ReactMarkdown;
}

declare module 'lodash.throttle' {
  function throttle<T extends (...args: any[]) => any>(
    func: T,
    wait?: number,
    options?: { leading?: boolean; trailing?: boolean },
  ): T & { cancel(): void; flush(): void };
  export default throttle;
}
