import { useState, useEffect } from "react";
import { useQuery } from "@tanstack/react-query";
import { active } from "../utils/format";
import { api, base, key } from "../services/workspace";
export function useInvoice(id: string) {
  const [events, show] = useState<unknown[]>([]);
  const {
    data: r,
    refetch,
    error,
  } = useQuery({
    queryKey: ["detail", id],
    queryFn: () => api("/invoices/" + id),
    refetchInterval: (q) =>
      ["QUEUED", "RUNNING"].includes(q.state.data?.status)
        ? 500
        : q.state.data?.status === "REVIEW"
          ? 30000
          : false,
  });
  useEffect(() => {
    // A new attempt must not inherit the previous attempt's longer event list.
    show([]);
    if (!key) {
      const stream = new EventSource(base + "/invoices/" + id + "/events");
      stream.onmessage = (e) => {
        show(JSON.parse(e.data));
        void refetch();
      };
      stream.addEventListener("complete", () => {
        stream.close();
        void refetch();
      });
      return () => stream.close();
    }
  }, [id, r?.attempt, refetch]);

  const streamData =
    r && events.length > r.events.length && active(r.status)
      ? events
      : (r?.events ?? []);
  return { r, streamData, error, refetch };
}
