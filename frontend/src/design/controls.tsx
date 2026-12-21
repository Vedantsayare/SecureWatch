import {
  type ButtonHTMLAttributes,
  type InputHTMLAttributes,
  type ReactNode,
  type SelectHTMLAttributes,
  type TextareaHTMLAttributes,
  forwardRef,
  useId,
} from "react";

import { cx } from "./cx";

type Variant = "primary" | "default" | "quiet" | "danger";

const VARIANTS: Record<Variant, string> = {
  primary: "bg-accent text-accent-ink border-accent hover:bg-ink hover:border-ink",
  default: "bg-surface text-ink border-line-strong hover:border-ink-2",
  quiet: "border-transparent text-ink-2 hover:text-ink hover:bg-hover",
  danger: "bg-surface text-critical border-line-strong hover:border-critical",
};

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: "sm" | "md";
  busy?: boolean;
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = "default", size = "md", busy, className, disabled, children, ...rest },
  ref,
) {
  return (
    <button
      ref={ref}
      type="button"
      aria-busy={busy || undefined}
      disabled={disabled || busy}
      className={cx(
        "inline-flex shrink-0 items-center justify-center gap-1.5 rounded border font-medium whitespace-nowrap",
        "disabled:cursor-default disabled:border-line disabled:bg-transparent disabled:text-ink-2",
        size === "sm" ? "h-7 px-2.5 text-label" : "h-8 px-3 text-table",
        VARIANTS[variant],
        className,
      )}
      {...rest}
    >
      {children}
    </button>
  );
});

/** A square button that holds one icon; the label is for assistive technology and the tooltip. */
export const IconButton = forwardRef<HTMLButtonElement, ButtonProps & { label: string }>(function IconButton(
  { label, className, children, ...rest },
  ref,
) {
  return (
    <button
      ref={ref}
      type="button"
      aria-label={label}
      title={label}
      className={cx(
        "inline-flex size-7 shrink-0 items-center justify-center rounded text-ink-2 hover:bg-hover hover:text-ink",
        className,
      )}
      {...rest}
    >
      {children}
    </button>
  );
});

const FIELD =
  "rounded border border-line-strong bg-surface text-table text-ink hover:border-ink-3 disabled:text-ink-2 disabled:border-line aria-invalid:border-critical";

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(function Input(
  { className, ...rest },
  ref,
) {
  return <input ref={ref} className={cx(FIELD, "h-8 w-full min-w-0 px-2.5", className)} {...rest} />;
});

export const Textarea = forwardRef<HTMLTextAreaElement, TextareaHTMLAttributes<HTMLTextAreaElement>>(
  function Textarea({ className, ...rest }, ref) {
    return <textarea ref={ref} rows={3} className={cx(FIELD, "w-full px-2.5 py-1.5", className)} {...rest} />;
  },
);

/** The browser's own menu: works with every keyboard, screen reader and phone. */
export const Select = forwardRef<HTMLSelectElement, SelectHTMLAttributes<HTMLSelectElement>>(function Select(
  { className, ...rest },
  ref,
) {
  return <select ref={ref} className={cx(FIELD, "h-8 px-2", className)} {...rest} />;
});

interface FieldProps {
  label: string;
  hint?: ReactNode;
  error?: string;
  children: (props: { id: string; "aria-describedby"?: string; "aria-invalid"?: true }) => ReactNode;
}

export function Field({ label, hint, error, children }: FieldProps) {
  const id = useId();
  const note = error ?? hint;
  return (
    <div>
      <label htmlFor={id} className="mb-1 block text-label text-ink-2">
        {label}
      </label>
      {children({
        id,
        ...(note ? { "aria-describedby": `${id}-note` } : {}),
        ...(error ? { "aria-invalid": true as const } : {}),
      })}
      {note && (
        <p id={`${id}-note`} className={cx("mt-1 text-label", error ? "text-critical" : "text-ink-2")}>
          {note}
        </p>
      )}
    </div>
  );
}

export function FormError({ children }: { children: ReactNode }) {
  if (!children) return null;
  return (
    <p role="alert" className="border-l-[3px] border-fill-critical py-0.5 pl-2.5 text-table text-critical">
      {children}
    </p>
  );
}

export function Checkbox({
  label,
  className,
  ...rest
}: InputHTMLAttributes<HTMLInputElement> & { label: ReactNode }) {
  return (
    <label className={cx("flex cursor-pointer items-center gap-2 text-table", className)}>
      <input type="checkbox" className="size-3.5 shrink-0 accent-accent" {...rest} />
      {label}
    </label>
  );
}

/** On and off are also written out, so the state never depends on colour or position alone. */
export function Toggle({
  on,
  onChange,
  label,
  disabled,
}: {
  on: boolean;
  onChange: (on: boolean) => void;
  label: string;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={on}
      aria-label={label}
      disabled={disabled}
      onClick={() => {
        onChange(!on);
      }}
      className="inline-flex items-center gap-2 rounded text-label text-ink-2"
    >
      <span
        className={cx(
          "flex h-4 w-7 items-center rounded border px-0.5",
          on ? "justify-end border-accent bg-accent" : "justify-start border-line-strong bg-surface",
        )}
      >
        <span className={cx("h-2.5 w-2.5 rounded-[2px]", on ? "bg-accent-ink" : "bg-ink-3")} />
      </span>
      <span className="w-5 text-left">{on ? "On" : "Off"}</span>
    </button>
  );
}
