import { useCallback, useEffect, useState } from "react";

function bookFromHash(): string | null {
  const match = /^#\/book\/([^/]+)$/.exec(window.location.hash);
  return match ? decodeURIComponent(match[1]) : null;
}

export function useBookRoute() {
  const [routeBookId, setRouteBookId] = useState<string | null>(bookFromHash);
  const navigate = useCallback((id: string | null) => {
    window.location.hash = id ? "/book/" + encodeURIComponent(id) : "/";
    setRouteBookId(id);
  }, []);

  useEffect(() => {
    const onHashChange = (): void => setRouteBookId(bookFromHash());
    window.addEventListener("hashchange", onHashChange);
    return () => window.removeEventListener("hashchange", onHashChange);
  }, []);

  return { routeBookId, navigate };
}
