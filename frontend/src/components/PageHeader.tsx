type PageHeaderProps = {
  title: string;
  eyebrow: string;
  action?: string;
};

export function PageHeader({ title, eyebrow, action }: PageHeaderProps) {
  return (
    <header className="page-header">
      <div>
        <span className="eyebrow">{eyebrow}</span>
        <h1>{title}</h1>
      </div>
      {action ? <button className="primary-button">{action}</button> : null}
    </header>
  );
}
