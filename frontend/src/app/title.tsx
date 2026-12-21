import { type ReactNode, createContext, useContext, useEffect, useMemo, useState } from "react";

const Context = createContext<{ title: string; set: (title: string) => void }>({ title: "", set: () => undefined });

export function TitleProvider({ children }: { children: ReactNode }) {
  const [title, set] = useState("");
  const value = useMemo(() => ({ title, set }), [title]);
  return <Context.Provider value={value}>{children}</Context.Provider>;
}

export const usePageTitle = () => useContext(Context).title;

/** Names the page in the top bar and in the browser tab. */
export function useTitle(title: string) {
  const { set } = useContext(Context);
  useEffect(() => {
    set(title);
    document.title = title ? `${title} · SecureWatch` : "SecureWatch";
  }, [title, set]);
}
