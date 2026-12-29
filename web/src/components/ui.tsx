import { CheckCircle2, AlertTriangle, XCircle, Clock } from "lucide-react";
import { useState, useEffect, useRef, type ReactNode } from "react";
export function Brand() {
  return (
    <div className="logo">
      <img src="/mark.svg" alt="" />
      <span>Proofline</span>
    </div>
  );
}
export function Loading({ message = "Loading invoices", error, retry }: any) {
  return (
    <div className="loading" role={error ? "alert" : "status"}>
      <Brand />
      {error || message}
      {error ? (
        <button onClick={retry}>Try again</button>
      ) : (
        <>
          <i />
          <i />
          <i />
        </>
      )}
    </div>
  );
}
export function Confirm({
  title,
  body,
  apply,
  close,
  label,
}: {
  title: string;
  body: ReactNode;
  apply: () => Promise<void>;
  close: () => void;
  label: string;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  const [pending, setPending] = useState(false);
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog
      ref={ref}
      aria-labelledby="confirm-title"
      onCancel={(e) => {
        e.preventDefault();
        if (!pending) close();
      }}
    >
      <h2 id="confirm-title">{title}</h2>
      {body}
      <div className="actions">
        <button
          autoFocus
          disabled={pending}
          className="outline"
          onClick={close}
        >
          Cancel
        </button>
        <button
          disabled={pending}
          onClick={async () => {
            setPending(true);
            try {
              await apply();
            } finally {
              close();
            }
          }}
        >
          {pending ? "Saving…" : label}
        </button>
      </div>
    </dialog>
  );
}
export function Metric({
  label,
  value,
  foot,
  icon: Icon,
  tone = "blue",
  onClick,
}: any) {
  const Tag = onClick ? "button" : "div";
  return (
    <Tag className={"metric " + tone} onClick={onClick}>
      <span>
        {Icon && <Icon size={16} />}
        {label}
      </span>
      <strong key={value}>{value}</strong>
      <small>{foot}</small>
    </Tag>
  );
}
export function Status({ s }: any) {
  const I =
    s === "APPROVED"
      ? CheckCircle2
      : s === "REVIEW"
        ? AlertTriangle
        : s === "REJECTED" || s === "FAILED"
          ? XCircle
          : Clock;
  return (
    <span className={"pill " + s}>
      <I size={14} />
      {s === "REVIEW" ? "Needs review" : s.toLowerCase()}
    </span>
  );
}
