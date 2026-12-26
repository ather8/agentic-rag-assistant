"use client";

import { createContext, useContext, useEffect, useState } from "react";

// Only hides buttons. src/proxy.ts is what actually refuses changes.
export const ReadOnlyContext = createContext(true);
export const useReadOnly = () => useContext(ReadOnlyContext);

export function useRole() {
  const [readOnly, setReadOnly] = useState(true); // no buttons until the role is known

  useEffect(() => {
    let isActive = true;
    fetch("/api/role", { cache: "no-store" })
      .then((response) => (response.ok ? response.json() : null))
      .then((body) => {
        if (isActive && body) setReadOnly(body.readOnly);
      })
      .catch(() => {});
    return () => {
      isActive = false;
    };
  }, []);

  return readOnly;
}
