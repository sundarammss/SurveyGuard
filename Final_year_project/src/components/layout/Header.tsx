interface HeaderProps {
  title: string;
  children?: React.ReactNode;
}

export function Header({ title, children }: HeaderProps) {
  return (
    <div className="h-16 flex items-center justify-between px-8 border-b border-[var(--color-border)] bg-[var(--color-bg-primary)]">
      <h1 className="text-xl font-semibold text-[var(--color-text-primary)]">{title}</h1>
      <div className="flex items-center space-x-4">
        {children}
      </div>
    </div>
  )
}
