import styles from "../page.module.css";

type Props = { eyebrow: string; title: string; subtitle: string; children?: React.ReactNode };

export function PageHeading({ eyebrow, title, subtitle, children }: Props) {
  return (
    <div className={styles.pageHeading}>
      <div><p className={styles.eyebrow}>{eyebrow}</p><h1>{title}</h1><p className={styles.subtitle}>{subtitle}</p></div>
      {children}
    </div>
  );
}
