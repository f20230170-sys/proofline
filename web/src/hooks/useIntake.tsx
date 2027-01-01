import { useState } from "react";
import { api } from "../services/workspace";
import type { Delivery } from "../types/batch";
import type { useWorkspace } from "./useWorkspace";

type IntakeContext = Pick<
  ReturnType<typeof useWorkspace>,
  "open" | "run" | "refetch" | "confirm" | "err" | "setToast"
>;

export function useIntake({
  open,
  run,
  refetch,
  confirm,
  err,
  setToast,
}: IntakeContext) {
  const [delivery, setDelivery] = useState<Delivery | null>(null);
  const [busy, submitting] = useState(false);
  function sample(name: string) {
    if (busy || !name) return;
    submitting(true);
    void run(async () =>
      open(1, (await api("/samples/" + encodeURIComponent(name), {})).id),
    ).finally(() => submitting(false));
  }
  function upload(file: File, po = false, append = false) {
    if (!file || busy) return;
    if (po && append) {
      confirm({
        title: "Append purchase orders?",
        body: (
          <p>
            {file.name} will add new orders only. Identical lines are skipped.
            If an existing order changes, nothing is imported.
          </p>
        ),
        label: "Append orders",
        apply: () => sendFile(file, true, true),
      });
      return;
    }
    if (po) {
      confirm({
        title: "Replace purchase register?",
        body: (
          <p>
            {file.name} will replace existing procurement data. The server
            checks the import lock before making any changes.
          </p>
        ),
        label: "Replace register",
        apply: () => sendFile(file, true),
      });
      return;
    }
    void sendFile(file, false);
  }
  async function sendFile(file: File, po: boolean, append = false) {
    submitting(true);
    try {
      await run(async () => {
        const body = new FormData();
        body.append("file", file);
        let res = await api(
          append
            ? "/procurement/append"
            : po
              ? "/procurement/import"
              : "/invoices",
          body,
        );
        if (!po) open(1, res.id);
        else if (append)
          setToast(
            res.added + " new lines added · " + res.unchanged + " unchanged",
          );
        else setToast(res + " rows imported");
      });
    } finally {
      submitting(false);
    }
  }
  async function sendBatch(
    files: File[],
    group: string,
    reader?: Delivery["reader"],
  ) {
    setDelivery({ group, files, reader, busy: true });
    const form = new FormData();
    files.forEach((file) => form.append("files", file));
    try {
      if (reader) form.append("reader", reader);
      const { results } = await api(
        reader ? "/demo/upload" : "/invoices/batch",
        form,
        "POST",
        group,
      );
      setDelivery({ group, results });
      await refetch();
      if (reader && results.length === 1 && results[0].id) {
        setDelivery(null);
        open(1, results[0].id);
      }
    } catch (cause) {
      // A lost response does not mean the server rolled back. Keep the same
      // file order and request key until the receipt is acknowledged.
      const message =
        cause instanceof Error ? cause.message : "Upload interrupted";
      setDelivery({ group, files, reader, error: message });
    }
  }
  function invoices(input: File[] | null, reader?: Delivery["reader"]) {
    const files = Array.from(input || []);
    if (!files.length || delivery?.busy) return;
    if (
      files.length > 10 ||
      files.reduce((size, f) => size + f.size, 0) > 36_000_000
    ) {
      err(
        "Split this into smaller batches: up to 10 files and 36 MB per request.",
      );
      return;
    }
    err("");
    setDelivery(null);
    if (!reader && files.length === 1) return upload(files[0]);
    const group = crypto.getRandomValues(new Uint32Array(4)).join("-");
    void sendBatch(files, group, reader);
  }
  const resetDemo = (workspace: string) =>
    confirm({
      title: "Reset demo runs?",
      body: (
        <p>
          Start a fresh demo in this workspace. The queue and metrics will start
          empty, with the original purchase orders and rules. Previous records
          stay in the database but leave this view. No invoices will run
          automatically.
        </p>
      ),
      label: "Reset demo runs",
      apply: async () => {
        submitting(true);
        try {
          await run(async () => {
            await api("/demo/reset", { workspace });
            setDelivery(null);
            open(1);
            setToast("Demo reset. All samples are ready to queue again.");
          });
        } finally {
          submitting(false);
        }
      },
    });
  const queueSet = (names: string[]) =>
    confirm({
      title: "Queue " + names.length + " synthetic invoices?",
      body: (
        <p>
          These runs use your configured providers and can change workspace
          balances. If interrupted, check the list before retrying.
        </p>
      ),
      label: "Queue set",
      apply: async () => {
        submitting(true);
        try {
          await run(async () => {
            for (const name of names)
              await api("/samples/" + encodeURIComponent(name), {});
            setToast(names.length + " samples submitted");
          });
        } finally {
          submitting(false);
        }
      },
    });
  return {
    busy,
    delivery,
    setDelivery,
    sample,
    upload,
    invoices,
    queueSet,
    resetDemo,
    sendBatch,
  };
}
