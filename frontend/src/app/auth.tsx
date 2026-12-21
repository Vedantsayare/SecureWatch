import { useQueryClient } from "@tanstack/react-query";
import { type ReactNode, createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";

import { ApiError, api, setSessionEndHandler } from "@/lib/api";
import type { Me } from "@/lib/types";

type State = { phase: "checking" } | { phase: "anonymous"; ended: boolean } | { phase: "signed-in"; me: Me };

interface Auth {
  state: State;
  /** Reads the account again; used after sign-in and after profile changes. */
  reload: () => Promise<void>;
  signOut: () => Promise<void>;
}

const Context = createContext<Auth | null>(null);

export function AuthProvider({ children }: { children: ReactNode }) {
  const client = useQueryClient();
  const [state, setState] = useState<State>({ phase: "checking" });
  const signedIn = useRef(false);

  const leave = useCallback(
    (ended: boolean) => {
      signedIn.current = false;
      client.clear();
      setState({ phase: "anonymous", ended });
    },
    [client],
  );

  const reload = useCallback(async () => {
    try {
      const me = await api.get<Me>("/auth/me");
      signedIn.current = true;
      setState({ phase: "signed-in", me });
    } catch (error) {
      if (!(error instanceof ApiError && error.status === 401)) leave(false);
    }
  }, [leave]);

  useEffect(() => {
    setSessionEndHandler(() => {
      leave(signedIn.current);
    });
    void reload();
    // A page restored from the back/forward cache would show old data without asking the server.
    const onShow = (e: PageTransitionEvent) => {
      if (e.persisted) window.location.reload();
    };
    window.addEventListener("pageshow", onShow);
    return () => {
      window.removeEventListener("pageshow", onShow);
    };
  }, [leave, reload]);

  const signOut = useCallback(async () => {
    try {
      await api.post("/auth/logout");
    } catch {
      // The local state is cleared in any case; the session then ends by itself.
    }
    leave(false);
  }, [leave]);

  const value = useMemo(() => ({ state, reload, signOut }), [state, reload, signOut]);
  return <Context.Provider value={value}>{children}</Context.Provider>;
}

export function useAuth(): Auth {
  const auth = useContext(Context);
  if (!auth) throw new Error("useAuth needs an AuthProvider");
  return auth;
}

/** The signed-in account. Only for components below the session guard. */
export function useMe(): Me {
  const { state } = useAuth();
  if (state.phase !== "signed-in") throw new Error("useMe needs a signed-in user");
  return state.me;
}

