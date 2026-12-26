import Link from "next/link";
import styles from "../page.module.css";

export const PAGES = [
  { href: "/", label: "Ask AI", icon: "⌕" },
  { href: "/library", label: "Document Library", icon: "▤" },
  { href: "/history", label: "Query History", icon: "◷" },
];

export function Navigation({ pathname }: { pathname: string }) {
  return (
    <nav className={styles.navigation} aria-label="Workspace navigation">
      {PAGES.map(({ href, label, icon }) => (
        <Link key={href} href={href} className={pathname === href ? styles.navActive : undefined} aria-current={pathname === href ? "page" : undefined}><span>{icon}</span> {label}</Link>
      ))}
    </nav>
  );
}
