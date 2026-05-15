import type { ReactNode } from "react";

type PageHeaderProps = {
  title: string;
  eyebrow: string;
  action?: string;
  rightSlot?: ReactNode;
};

export function PageHeader({ title, eyebrow, action, rightSlot }: PageHeaderProps) {
  return (
    <header className="page-header">
      <div>
        <span className="eyebrow">{eyebrow}</span>
        <h1>{title}</h1>
      </div>
      {rightSlot ?? (action ? <button className="primary-button">{action}</button> : null)}
    </header>
  );
}
