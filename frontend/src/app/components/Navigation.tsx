import { useEffect, useState } from "react";
import styles from "../page.module.css";

export const SECTIONS = [
  { id: "ask", label: "Ask AI", icon: "⌕" },
  { id: "overview", label: "Overview", icon: "◫" },
  { id: "documents", label: "Document Library", icon: "▤" },
  { id: "history", label: "Query History", icon: "◷" },
];

// The current section is the last one whose top has passed the upper third of the window.
export function useActiveSection() {
  const [active, setActive] = useState(SECTIONS[0].id);
  useEffect(() => {
    function update() {
      const tops = SECTIONS.map(({ id }) => ({ id, top: document.getElementById(id)?.getBoundingClientRect().top ?? Infinity }));
      let current = tops.filter(({ top }) => top <= window.innerHeight * 0.35).pop()?.id ?? SECTIONS[0].id;
      // The last sections may be too short to reach that line, so handle the end of the page
      const atEnd = window.scrollY > 0 && window.innerHeight + window.scrollY >= document.documentElement.scrollHeight - 2;
      if (atEnd) {
        const chosen = tops.find(({ id }) => `#${id}` === window.location.hash);
        current = chosen && chosen.top >= 0 ? chosen.id : SECTIONS[SECTIONS.length - 1].id;
      }
      setActive(current);
    }
    update();
    const observer = new ResizeObserver(update);
    observer.observe(document.body);
    window.addEventListener("scroll", update, { passive: true });
    window.addEventListener("hashchange", update);
    return () => {
      observer.disconnect();
      window.removeEventListener("scroll", update);
      window.removeEventListener("hashchange", update);
    };
  }, []);
  return active;
}

export function Navigation({ active }: { active: string }) {
  return (
    <nav className={styles.navigation} aria-label="Workspace navigation">
      {SECTIONS.map(({ id, label, icon }) => (
        <a key={id} href={`#${id}`} className={active === id ? styles.navActive : undefined} aria-current={active === id ? "location" : undefined}><span>{icon}</span> {label}</a>
      ))}
    </nav>
  );
}
