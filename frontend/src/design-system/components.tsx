// 设计系统基础控件：Button / Chip / Spinner / SegmentedControl / EmptyState。
// 所有控件键盘可达、焦点可见，样式只引用 tokens。

import { forwardRef, type ButtonHTMLAttributes, type ReactNode } from "react";

type ButtonVariant = "primary" | "secondary" | "ghost" | "danger";

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: ButtonVariant;
  size?: "md" | "sm";
  iconOnly?: boolean;
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = "secondary", size = "md", iconOnly = false, className, ...rest },
  ref,
) {
  const classes = [
    "xr-btn",
    `xr-btn--${variant}`,
    size === "sm" ? "xr-btn--sm" : "",
    iconOnly ? "xr-btn--icon" : "",
    className ?? "",
  ]
    .filter(Boolean)
    .join(" ");
  return <button ref={ref} className={classes} {...rest} />;
});

export type ChipTone = "neutral" | "active" | "ok" | "bad" | "warn" | "outline";

export function Chip({
  tone = "neutral",
  children,
  pulse = false,
  title,
}: {
  tone?: ChipTone;
  children: ReactNode;
  pulse?: boolean;
  title?: string;
}) {
  return (
    <span className={`xr-chip xr-chip--${tone}`} title={title}>
      {pulse && <span className="xr-dot xr-dot--pulse" style={{ background: "currentColor" }} />}
      {children}
    </span>
  );
}

export function Spinner({ label }: { label?: string }) {
  return (
    <span role="status" aria-label={label ?? "加载中"} style={{ display: "inline-flex" }}>
      <span className="xr-spinner" aria-hidden="true" />
    </span>
  );
}

export interface SegmentedOption<T extends string> {
  value: T;
  label: ReactNode;
  icon?: ReactNode;
}

export function SegmentedControl<T extends string>({
  options,
  value,
  onChange,
  ariaLabel,
}: {
  options: SegmentedOption<T>[];
  value: T;
  onChange(value: T): void;
  ariaLabel: string;
}) {
  return (
    <div className="xr-segmented" role="group" aria-label={ariaLabel}>
      {options.map((option) => (
        <button
          key={option.value}
          type="button"
          className="xr-segmented__item"
          aria-pressed={option.value === value}
          onClick={() => onChange(option.value)}
        >
          {option.icon}
          {option.label}
        </button>
      ))}
    </div>
  );
}

export function EmptyState({
  icon,
  title,
  body,
  action,
}: {
  icon?: ReactNode;
  title: string;
  body?: ReactNode;
  action?: ReactNode;
}) {
  return (
    <div
      style={{
        display: "flex",
        flexDirection: "column",
        alignItems: "center",
        gap: "var(--xr-space-3)",
        padding: "var(--xr-space-10) var(--xr-space-6)",
        textAlign: "center",
        color: "var(--xr-text-secondary)",
      }}
    >
      {icon && <div style={{ color: "var(--xr-text-tertiary)" }}>{icon}</div>}
      <h2 style={{ fontSize: "var(--xr-text-lg)", color: "var(--xr-text)" }}>{title}</h2>
      {body && <div style={{ maxWidth: 460, fontSize: "var(--xr-text-sm)" }}>{body}</div>}
      {action}
    </div>
  );
}
