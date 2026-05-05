declare namespace JSX {
  interface IntrinsicElements {
    [elementName: string]: any;
  }
}

interface ImportMeta {
  env: {
    VITE_API_BASE?: string;
  };
}

declare module "react" {
  export const StrictMode: any;
  export function useEffect(effect: () => void | (() => void), deps?: unknown[]): void;
  export function useMemo<T>(factory: () => T, deps: unknown[]): T;
  export function useRef<T>(initialValue: T): { current: T };
  export function useState<T>(
    initialState: T
  ): [T, (value: T | ((previous: T) => T)) => void];
  const React: { StrictMode: any };
  export default React;
}

declare module "react-dom/client" {
  export function createRoot(element: HTMLElement): {
    render(children: any): void;
  };
}

declare module "react/jsx-runtime" {
  export const jsx: any;
  export const jsxs: any;
  export const Fragment: any;
}
